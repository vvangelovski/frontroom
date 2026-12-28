"""
People log in with an email address, and their primary key is a UUID. Two speakers each see their own talks: "sam" and
"tess". "uma" sees all of them, and "nel" none.
"""

from django.contrib.auth.models import Group
from django.core.management import call_command

from talks.models import Booking, Talk

from .world import HostTests, add_person, allow, login_name, make_pages, person, seed_talks

MAY = [
    f"talks.{name}_{model}" for name in ["view", "add", "change"] for model in ["talk", "booking"]
]


def seed():
    make_pages()
    seed_talks()


def seed_after():
    speakers = Group.objects.get(name="Talks")
    allow(speakers, *MAY)
    office = Group.objects.create(name="Office")
    allow(office, *MAY, "talks.see_every_talk", "talks.delete_talk")
    add_person("tess", speakers, is_staff=True)
    add_person("uma", office, is_staff=True)
    Talk.objects.update(speaker=person("sam"))
    wasps = Talk.objects.create(title="Wasps", seats=5, is_public=True, speaker=person("tess"))
    Booking.objects.create(talk=wasps, name="Of Tess", email="t@example.com")


class Always(HostTests):
    """The same with the host's own rules and with ``OwnedAdmin``, before, during and after."""

    def setUp(self):
        super().setUp()
        self.bees, self.wasps = (Talk.objects.get(title=title) for title in ["Bees", "Wasps"])

    def page(self, name, model="talk", record=None, part="change"):
        self.be(name)
        path = f"{record.pk}/{part}/" if record else ""
        return self.client.get(f"/django-admin/talks/{model}/{path}")

    def test_a_person_without_a_username(self):
        sam = person("sam")
        self.assertFalse(hasattr(sam, "username"))
        self.assertEqual(len(str(sam.pk)), 36)
        call_command("createsuperuser", email="new@example.com", interactive=False, verbosity=0)
        self.assertEqual(login_name("new"), person("new").get_username())

    def test_lists(self):
        for name, mine, other in [("sam", "Bees", "Wasps"), ("tess", "Wasps", "Bees")]:
            page = self.page(name)
            self.assertContains(page, mine)
            self.assertNotContains(page, other)
            self.assertNotContains(self.page(name, "booking"), other)
        page = self.page("uma")
        self.assertContains(page, "Bees")
        self.assertContains(page, "Wasps")
        self.assertEqual(self.page("nel").status_code, 403)

    def test_the_address_of_somebody_elses(self):
        booking = self.wasps.bookings.get()
        for part in ["change", "delete", "history"]:
            for model, record in [("talk", self.wasps), ("booking", booking)]:
                page = self.page("sam", model, record, part)
                self.assertIn(page.status_code, (302, 403), (part, model))
        self.assertEqual(self.page("tess", record=self.wasps).status_code, 200)
        self.assertEqual(self.page("uma", record=self.wasps).status_code, 200)
        self.assertEqual(self.page("nel", record=self.wasps).status_code, 403)

    def test_sending_a_change(self):
        address = f"/django-admin/talks/talk/{self.wasps.pk}/change/"
        for name, title in [
            ("sam", "Wasps"),
            ("nel", "Wasps"),
            ("tess", "By tess"),
            ("uma", "By uma"),
        ]:
            self.be(name)
            sent = {
                "title": f"By {name}",
                "seats": 5,
                "is_public": "on",
                "speaker": self.wasps.speaker_id,
            }
            self.client.post(address, sent)
            self.wasps.refresh_from_db()
            self.assertEqual(self.wasps.title, title)

    def test_actions(self):
        """With the number of somebody else's record sent along."""
        both = [self.bees.pk, self.wasps.pk]
        for name, left in [("nel", {"Bees", "Wasps"}), ("sam", {"Wasps"}), ("uma", set())]:
            self.be(name)
            sent = {"action": "hide", "_selected_action": both}
            self.client.post("/django-admin/talks/talk/", sent)
            public = Talk.objects.filter(is_public=True).values_list("title", flat=True)
            self.assertEqual(set(public), left, name)

    def test_a_booking_for_somebody_elses_talk(self):
        self.be("sam")
        sent = {"talk": self.wasps.pk, "name": "Moved", "email": "x@example.com"}
        self.client.post("/django-admin/talks/booking/add/", sent)
        self.client.post(
            f"/django-admin/talks/booking/{self.bees.bookings.first().pk}/change/", sent
        )
        self.assertFalse(Booking.objects.filter(name="Moved").exists())

    def test_the_owner_of_a_new_talk_and_of_one_that_is_there(self):
        self.be("sam")
        sent = {"title": "Ants", "seats": 1, "speaker": person("tess").pk}
        self.assertEqual(self.client.post("/django-admin/talks/talk/add/", sent).status_code, 302)
        self.assertEqual(Talk.objects.get(title="Ants").speaker, person("sam"))
        self.client.post(f"/django-admin/talks/talk/{self.bees.pk}/change/", sent)
        self.bees.refresh_from_db()
        self.assertEqual(self.bees.speaker, person("sam"))
