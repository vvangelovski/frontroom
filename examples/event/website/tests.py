from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db.models import F
from django.test import TestCase
from django.utils import timezone

from event.models import Session, Ticket, TicketKind
from frontroom.testing import GeneralChecks, SiteChecks

from .models import ContentPage

SEEDS = ["seed_event", "seed_website"]


class Checks(GeneralChecks, TestCase):
    seeds = SEEDS
    roles = {
        "admin": ["/cms/", "/data/"],
        "organiser": ["/data/"],
        "door": ["/data/"],
        "writer": ["/cms/"],
    }
    hidden = ["Ana Prieto", "@example.com"]


class EventTests(SiteChecks, TestCase):
    seeds = SEEDS

    def reserve(self, name="Gita Rao", kind="Workshop seat", follow=True):
        page = ContentPage.objects.get(slug="tickets")
        sent = {
            "block": page.body[0].id,
            "kind": TicketKind.objects.get(name=kind).pk,
            "name": name,
            "email": "gita@example.com",
        }
        return self.client.post("/tickets/", sent, follow=follow)

    def test_reserving_until_nothing_is_left(self):
        # Three places, of which one is paid and one was cancelled.
        for _ in range(2):
            self.assertContains(self.reserve(), "You have a ticket")
        self.assertEqual(self.reserve().status_code, 422)
        self.assertContains(self.client.get("/tickets/"), "Sold out")
        self.assertEqual(Ticket.objects.filter(name="Gita Rao").count(), 2)

    def test_the_last_one_goes_while_someone_fills_in_the_form(self):
        from website.forms import TicketForm

        kind = TicketKind.objects.get(name="Workshop seat")
        sent = {"kind": kind.pk, "name": "Slow", "email": "slow@example.com"}
        form = TicketForm(sent, records=TicketKind.objects.with_left())
        self.assertTrue(form.is_valid())
        TicketKind.objects.filter(pk=kind.pk).update(places=1)
        self.assertIsNone(form.save())
        self.assertEqual(form.get_success_url(None), "/sold-out/")
        self.assertFalse(Ticket.objects.filter(name="Slow").exists())

    def test_giving_a_ticket_back(self):
        self.reserve()
        ticket = Ticket.objects.get(name="Gita Rao")
        page = self.client.post(ticket.get_absolute_url(), follow=True)
        self.assertContains(page, "given back")
        paid = Ticket.objects.get(name="Ana Prieto")
        self.client.post(paid.get_absolute_url())
        paid.refresh_from_db()
        self.assertEqual(paid.status, "paid")

    def test_the_door_lets_people_in_and_changes_nothing_else(self):
        self.log_in("door")
        ticket = Ticket.objects.get(name="Ana Prieto")
        found = self.client.get("/data/event/ticket/", {"q": ticket.short_code})
        self.assertContains(found, "Ana Prieto")
        self.assertNotContains(found, "Ben Carter")
        self.assertEqual(list(self.buttons(ticket)), ["Let in"])
        self.press(ticket, "Let in")
        self.assertIsNotNone(ticket.arrived)
        self.client.post(f"/data/event/ticket/{ticket.pk}/change/", {"name": "Someone"})
        ticket.refresh_from_db()
        self.assertEqual(ticket.name, "Ana Prieto")

    def test_the_timetable(self):
        talk = Session.objects.get(slug="words-before-boxes")
        # The seeds are for today, so another one may be on while this runs.
        Session.objects.exclude(pk=talk.pk).update(start=F("start") + timedelta(days=7))
        Session.objects.filter(pk=talk.pk).update(
            start=timezone.now() - timedelta(minutes=5), notice="In the garden"
        )
        page = self.client.get("/")
        self.assertContains(page, "In the garden")
        self.assertContains(page, "On now", count=1)

    def test_one_session_at_a_time_in_a_room(self):
        talk = Session.objects.get(slug="words-before-boxes")
        other = Session.objects.get(slug="a-page-that-loads-on-a-bus")
        talk.start = other.start + timedelta(minutes=30)
        with self.assertRaises(ValidationError):
            talk.full_clean()
        talk.start = other.end
        talk.full_clean()
