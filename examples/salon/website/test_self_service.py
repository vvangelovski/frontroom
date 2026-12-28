"""Customers and their own bookings: who sees what, what they can change, and what happens at the same moment."""

import re
from datetime import timedelta
from html.parser import HTMLParser
from io import StringIO
from threading import Barrier, Thread
from unittest import mock
from urllib.parse import urlsplit

from django.contrib.auth.models import User
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.db import connection
from django.test import Client, RequestFactory, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from wagtail.models import Page, Site

from frontroom.testing import HOST, SiteChecks
from salon import access
from salon import booking as actions
from salon.models import AccessEntry, Booking, Event, PrivateLink, Quarter, Service
from salon.times import able, last_day, offered

from .models import ContentPage

SEEDS = ["seed_salon", "seed_website"]
OTHER_HOST = "127.0.0.1:8000"


class Forms(HTMLParser):
    """The forms of a page, each with what a browser sends if nobody touches it."""

    def __init__(self, response):
        super().__init__()
        self.forms, self.box, self.is_text = [], None, False
        self.feed(response.content.decode())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self.forms.append({"method": attrs.get("method", "get"), "fields": {}, "options": []})
        elif not self.forms:
            return
        elif tag == "input" and attrs.get("name"):
            self.forms[-1]["fields"][attrs["name"]] = attrs.get("value", "")
        elif tag == "select":
            self.box = attrs["name"]
            self.forms[-1]["fields"][self.box] = ""
        elif tag == "option" and self.box:
            self.forms[-1]["options"].append(attrs["value"])
            if "selected" in attrs:
                self.forms[-1]["fields"][self.box] = attrs["value"]
        elif tag == "textarea":
            self.box, self.is_text = attrs["name"], True
            self.forms[-1]["fields"][self.box] = ""

    def handle_data(self, data):
        if self.is_text:
            # Django begins a textarea with a line break, and browsers leave it out.
            self.forms[-1]["fields"][self.box] += data.removeprefix("\n")

    def handle_endtag(self, tag):
        if tag in ("select", "textarea"):
            self.box, self.is_text = None, False

    def of(self, action, number=0):
        found = [form for form in self.forms if form["fields"].get("action") == action]
        return found[number] if len(found) > number else None


class Portal:
    """What the tests below do as a customer."""

    page = "/your-visits/"

    def find_people(self):
        self.nora, self.tomas = (User.objects.get(username=n) for n in ["nora", "tomas"])
        self.mine, self.second = self.nora.bookings.order_by("starts")
        self.his = self.tomas.bookings.get()

    def visitor(self, name=None, host=HOST):
        client = Client(HTTP_HOST=host)
        if name:
            client.force_login(User.objects.get(username=name))
        return client

    def with_link(self, booking, host=HOST):
        link, secret = PrivateLink.make(booking)
        client = self.visitor(host=host)
        client.get(reverse("open_link", args=[secret]))
        return client, link, secret

    def look(self, client, booking=None):
        return client.get(self.page + (f"?booking={booking.pk}" if booking else ""), follow=True)

    def send(self, client, booking, action, page=None, number=0, **changes):
        """Fills in the form on ``page``, or on the page as it is now."""
        form = Forms(page or self.look(client, booking)).of(action, number)
        self.assertIsNotNone(form, f"no form to {action}")
        data = {**form["fields"], **changes}
        if action == "move" and "start" not in changes:
            data["start"] = form["options"][1]
        return client.post(f"{self.page}?booking={booking.pk}", data), data


class SelfServiceTests(Portal, SiteChecks, TestCase):
    seeds = SEEDS

    def setUp(self):
        super().setUp()
        self.find_people()

    def state(self, *bookings):
        found = Booking.objects.filter(pk__in=[b.pk for b in bookings or [self.mine]])
        return list(found.order_by("pk").values())

    # What they see

    def test_an_account_sees_all_of_its_own_and_nothing_else(self):
        page = self.look(self.visitor("nora"))
        for booking in [self.mine, self.second]:
            self.assertContains(page, f"?booking={booking.pk}")
        self.assertNotContains(page, f"?booking={self.his.pk}")
        self.assertContains(page, "What happened")
        for secret in ["coins", "Tomas", self.mine.code, "555 02"]:
            self.assertNotContains(page, secret)

    def test_somebody_elses_number(self):
        before = self.state(self.his)
        client = self.visitor("nora")
        form = Forms(self.look(client, self.mine)).of("cancel")["fields"]
        for number in [self.his.pk, 0, 10**17, "x", "", "²", "1\0"]:
            with self.subTest(number=number):
                page = client.get(self.page, {"booking": number})
                self.assertContains(page, "nothing to show here")
                self.assertIsNone(Forms(page).of("cancel"))
                page = client.post(f"{self.page}?booking={number}", form)
                self.assertContains(page, "nothing to show here")
        self.assertEqual(self.state(self.his), before)
        self.assertEqual(self.mine.events.count(), 1)

    def test_the_address_names_the_booking(self):
        """Otherwise an open page would show another one as soon as the first is cancelled."""
        linked, _, _ = self.with_link(self.second)
        for client, booking in [(self.visitor("nora"), self.mine), (linked, self.second)]:
            page = client.get(self.page)
            self.assertRedirects(page, f"{self.page}?booking={booking.pk}")
            self.assertIn("no-store", page["Cache-Control"])
            form = Forms(self.look(client, booking)).of("cancel")["fields"]
            client.post(self.page, form)
            booking.refresh_from_db()
            self.assertEqual(booking.status, "booked")

    def test_strangers(self):
        client = self.visitor()
        page = self.look(client, self.mine)
        self.assertContains(page, "nothing to show here")
        self.assertContains(page, "Sign in")
        self.assertNotContains(page, "Dry cut")

    def test_signing_in_and_out(self):
        page = self.client.get(self.page)
        login = re.search(r'href="(/cms/login/\?next=[^"]+)"', page.content.decode())[1]
        sent = {"username": "nora", "password": "example", "next": self.page}
        page = self.client.post(login, sent, follow=True)
        self.assertEqual(page.request["PATH_INFO"], self.page)
        self.assertContains(page, "Dry cut")
        self.assertEqual(self.client.get("/data/", follow=True).request["PATH_INFO"], "/cms/login/")
        self.client.post(reverse("sign_out"))
        self.assertNotContains(self.look(self.client), "Dry cut")

    def test_a_booking_made_while_signed_in_is_in_the_list(self):
        client, desk = self.visitor("nora"), self.visitor("desk")
        service = Service.objects.get(slug="wash-and-cut")
        first = timezone.localdate() + timedelta(days=3)
        days = offered(service, able(service), first, last_day()).values()
        times = [time for day in days for time in day]
        for person, start, owner in [(client, times[0], self.nora), (desk, times[-1], None)]:
            time = timezone.localtime(start).strftime("%Y-%m-%dT%H:%M")
            sent = {"name": "Somebody New", "email": "new@example.com"}
            person.post(f"/book/wash-and-cut/?time={time}", sent)
            booking = Booking.objects.get(name="Somebody New", starts=start)
            self.assertEqual(booking.customer, owner)
            self.assertEqual(booking.site, Site.objects.get())
            self.assertEqual([event.kind for event in booking.events.all()], ["booked"])
        self.assertContains(self.look(client), "Wash and cut")

    def test_no_history_that_nobody_wrote_down(self):
        Event.objects.all().delete()
        page = self.look(self.visitor("nora"), self.mine)
        self.assertContains(page, "Dry cut")
        self.assertNotContains(page, "What happened")

    # Private links

    def test_a_link_opens_one_booking_and_no_list(self):
        client, _, secret = self.with_link(self.mine)
        page = client.get(reverse("open_link", args=[secret]), follow=True)
        self.assertEqual(page.redirect_chain, [(f"{self.page}?booking={self.mine.pk}", 302)])
        self.assertContains(page, "Dry cut")
        self.assertNotContains(page, secret)
        self.assertContains(page, "With an account, you see all of them here.")
        self.assertNotContains(page, f"?booking={self.second.pk}")
        for other in [self.second, self.his]:
            self.assertContains(self.look(client, other), "nothing to show here")
        self.assertNotIn(secret, str(dict(client.session)))

    def test_opening_a_link_changes_nothing(self):
        before = self.state()
        _, secret = PrivateLink.make(self.mine)
        for query in ["", "?action=cancel", "?cancel=1"]:
            for method in ["get", "head", "post"]:
                getattr(self.visitor(), method)(reverse("open_link", args=[secret]) + query)
        self.assertEqual(self.state(), before)

    def test_a_link_that_ended(self):
        client, link, secret = self.with_link(self.mine)
        form = Forms(self.look(client, self.mine)).of("cancel")["fields"]
        self.assertEqual(link.expires, self.mine.ends + timedelta(days=1))
        link.expires = timezone.now() - timedelta(seconds=1)
        link.save()
        self.refused(client, secret, form)

    def test_a_link_that_staff_stopped(self):
        client, _, secret = self.with_link(self.mine)
        form = Forms(self.look(client, self.mine)).of("cancel")["fields"]
        old = self.mine.get_absolute_url()
        self.assertEqual(client.get(old).status_code, 200)
        self.log_in("desk")
        self.press(self.mine, "Stop private links")
        self.refused(client, secret, form)
        self.assertEqual(client.get(old).status_code, 404)
        self.assertEqual(client.post(old).status_code, 404)
        self.assertContains(self.look(self.visitor("nora"), self.mine), "Dry cut")
        self.log_in("ivo")
        self.assertNotIn("Stop private links", self.buttons(self.his) if self.is_ivos() else {})

    def is_ivos(self):
        return self.his.stylist.user_id == User.objects.get(username="ivo").pk

    def refused(self, client, secret, form):
        """The page that's open, its form and the link itself."""
        before = self.state()
        self.assertContains(self.look(client, self.mine), "nothing to show here")
        page = client.post(f"{self.page}?booking={self.mine.pk}", form)
        self.assertContains(page, "nothing to show here")
        page = client.get(reverse("open_link", args=[secret]), follow=True)
        self.assertEqual(page.request["PATH_INFO"], "/appointment/link/")
        self.assertContains(page, "doesn’t work any more")
        self.assertNotContains(page, "Dry cut")
        self.assertEqual(self.state(), before)

    def test_another_owner(self):
        """Another address or account: every way in that the last one had is closed."""
        for name, value in [("email", "new@example.com"), ("customer", self.tomas)]:
            with self.subTest(name=name):
                client, _, _ = self.with_link(self.mine)
                old = self.mine.get_absolute_url()
                stale = Booking.objects.get(pk=self.mine.pk)
                setattr(self.mine, name, value)
                self.mine.save()
                self.assertContains(self.look(client, self.mine), "nothing to show here")
                self.assertEqual(client.get(old).status_code, 404)
                # A copy from before can't bring the old address back.
                stale.save(update_fields=["note"])
                self.assertEqual(client.get(old).status_code, 404)
        self.assertContains(self.look(self.visitor("nora"), self.mine), "nothing to show here")
        self.assertContains(self.look(self.visitor("tomas"), self.mine), "Dry cut")

    def test_a_new_address_at_the_front_desk(self):
        client, _, _ = self.with_link(self.mine)
        self.log_in("desk")
        start = timezone.localtime(self.mine.starts)
        sent = {
            "service": self.mine.service_id, "stylist": self.mine.stylist_id,
            "starts_0": start.date().isoformat(), "starts_1": f"{start:%H:%M}",
            "minutes": self.mine.minutes, "price": self.mine.price, "name": self.mine.name,
            "email": "right@example.com", "phone": "", "wish": "", "note": "",
        }  # fmt: skip
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(f"/data/salon/booking/{self.mine.pk}/change/", sent)
        self.assertContains(self.look(client, self.mine), "nothing to show here")
        self.assertEqual([letter.to for letter in mail.outbox], [["right@example.com"]])
        self.assertIn("new link", mail.outbox[0].body)

    def test_asking_for_a_new_link(self):
        address = reverse("ask_link")
        answers = []
        for email in ["NORA@example.com", "nobody@example.com", "gustav.holm@example.net"]:
            page = self.client.post(address, {"email": email}, follow=True)
            answers.append((page.status_code, page.redirect_chain, page.content))
        self.assertEqual(answers[0], answers[1])
        self.assertEqual(answers[0], answers[2])
        self.assertEqual([letter.to for letter in mail.outbox], [["nora@example.com"]] * 2)
        # Not again right away, so nobody can fill somebody's mailbox.
        self.client.post(address, {"email": "nora@example.com"})
        self.assertEqual(len(mail.outbox), 2)
        for _ in range(2):
            page = self.client.post(address, {"email": "nora@example.com"})
        self.assertContains(page, "a lot at once", status_code=422)

    def test_the_secret_is_nowhere_else(self):
        with self.assertLogs("salon.access", "INFO") as logs:
            self.client.get(reverse("open_link", args=["guess-guess"]))
        _, _, secret = self.with_link(self.mine)
        self.assertNotIn("guess-guess", str(logs.output))
        for model in [PrivateLink, AccessEntry, Booking, Event]:
            self.assertNotIn(secret, str(list(model.objects.values())))
        for name in ["django.server", "django.request"]:
            with self.subTest(name=name):
                record = mock.Mock(
                    msg='"%s" %s', args=(f"GET /appointment/link/{secret}/ HTTP/1.1", "302")
                )
                import logging

                for keep in logging.getLogger(name).filters:
                    keep.filter(record)
                self.assertNotIn(secret, record.args[0])
                self.assertIn("/appointment/link/…/ HTTP/1.1", record.args[0])

    def test_what_browsers_and_caches_are_told(self):
        client, _, secret = self.with_link(self.mine)
        opened = client.get(reverse("open_link", args=[secret]))
        self.assertEqual(opened["Referrer-Policy"], "no-referrer")
        found = self.look(client, self.mine)
        self.assertEqual(found["Referrer-Policy"], "same-origin")
        wrong, _ = self.send(client, self.mine, "move", start="x")
        done, _ = self.send(client, self.mine, "cancel")
        self.assertEqual((wrong.status_code, done.status_code), (422, 302))
        for response in [opened, found, wrong, done]:
            self.assertIn("no-store", response["Cache-Control"])
            self.assertIn("private", response["Cache-Control"])
        # The other pages are as they were.
        self.assertNotIn("no-store", self.client.get("/find-us/").get("Cache-Control", ""))

    def test_the_cache_of_the_whole_site(self):
        from django.conf import settings

        around = [
            "django.middleware.cache.UpdateCacheMiddleware",
            *settings.MIDDLEWARE,
            "django.middleware.cache.FetchFromCacheMiddleware",
        ]
        with override_settings(MIDDLEWARE=around):
            self.assertContains(self.look(self.visitor("nora"), self.mine), "Dry cut")
            self.assertNotContains(self.look(self.visitor(), self.mine), "Dry cut")

    def test_the_salons_own_log(self):
        client, link, secret = self.with_link(self.mine)
        self.send(client, self.mine, "move")
        self.send(client, self.mine, "cancel")
        link.booking.links.revoke()
        self.visitor().get(reverse("open_link", args=[secret]))
        found = AccessEntry.objects.order_by("pk").values_list("what", "booking", "link")
        whats = ["opened", "move", "cancel", "refused"]
        self.assertEqual(list(found), [(what, self.mine.pk, link.pk) for what in whats])
        nora = self.visitor("nora")
        for _ in range(3):
            self.look(nora, self.second)
        found = AccessEntry.objects.filter(user=self.nora)
        self.assertEqual([entry.what for entry in found], ["opened"])
        self.assertNotContains(self.look(nora, self.mine), "Came in")
        self.log_in("desk")
        self.assertEqual(self.client.get("/data/salon/accessentry/").status_code, 403)
        self.log_in("admin")
        self.assertContains(self.client.get("/data/salon/accessentry/"), "Came in")

    # Two websites

    def test_another_website(self):
        """The same address, account and link under another host name."""
        home = Page.objects.get(depth=1).add_child(
            instance=ContentPage(title="Other", slug="other", body=[("appointment", {})])
        )
        site = Site.objects.create(hostname="127.0.0.1", port=8000, root_page=home)
        self.page = "/"
        before = self.state()
        nora = self.visitor("nora", OTHER_HOST)
        linked, _, secret = self.with_link(self.mine, OTHER_HOST)
        for client in [nora, linked]:
            page = self.look(client, self.mine)
            self.assertContains(page, "nothing to show here")
            block = home.body[0].id
            sent = {"block": block, "action": "cancel", "seen": self.mine.seen}
            client.post(f"/?booking={self.mine.pk}", sent)
        page = linked.get(reverse("open_link", args=[secret]), follow=True)
        self.assertEqual(page.request["PATH_INFO"], "/appointment/link/")
        for address in [self.mine.get_absolute_url(), f"{self.mine.get_absolute_url()}move/"]:
            self.assertEqual(linked.get(address).status_code, 404)
            self.assertEqual(linked.post(address).status_code, 404)
        self.client = linked
        linked.post(reverse("ask_link"), {"email": "nora@example.com"})
        self.assertEqual(mail.outbox, [])
        self.assertEqual(self.state(), before)
        # And there, the bookings of that one.
        Booking.objects.filter(pk=self.mine.pk).update(site=site)
        self.assertContains(self.look(nora, self.mine), "Dry cut")
        self.assertNotContains(
            self.visitor("nora").get("/your-visits/", follow=True), f"?booking={self.mine.pk}"
        )

    # What they change

    def test_moving(self):
        client, _, _ = self.with_link(self.mine)
        with self.captureOnCommitCallbacks(execute=True):
            response, sent = self.send(client, self.mine, "move", wish="By the window")
        self.assertEqual(response.status_code, 302)
        page = client.get(urlsplit(response["Location"])._replace(fragment="").geturl())
        self.assertContains(page, "Done. This is how it is now.")
        before = self.mine.starts
        self.mine.refresh_from_db()
        self.assertNotEqual(self.mine.starts, before)
        self.assertEqual(timezone.localtime(self.mine.starts).isoformat(), sent["start"])
        self.assertEqual(self.mine.wish, "By the window")
        self.assertEqual([e.kind for e in self.mine.events.all()], ["booked", "moved"])
        self.assertEqual(len(mail.outbox), 1)
        # Longer ones are sent in a code that breaks links, and shows them broken in the terminal.
        self.assertLess(max(map(len, mail.outbox[0].body.splitlines())), 78)
        self.log_in("desk")
        time = timezone.localtime(self.mine.starts)
        self.assertContains(self.client.get(f"/data/?day={time.date()}"), "Nora Field")

    def test_somebody_else_takes_the_time(self):
        client = self.visitor("nora")
        page = self.look(client, self.mine)
        start = Forms(page).of("move")["options"][3]
        other = next(
            time
            for times in offered(
                self.mine.service, [self.mine.stylist], timezone.localdate(), last_day()
            ).values()
            for time in times
            if timezone.localtime(time).isoformat() == start
        )
        actions.book(
            self.mine.service, other, self.mine.stylist, name="Faster", email="f@example.com"
        )
        before, count = self.state(), Quarter.objects.filter(booking=self.mine).count()
        response, _ = self.send(client, self.mine, "move", page, start=start, wish="Still <here>")
        self.assertContains(response, "That time is taken now", status_code=422)
        self.assertContains(response, "Still &lt;here&gt;", status_code=422)
        self.assertEqual(self.state(), before)
        self.assertEqual(Quarter.objects.filter(booking=self.mine).count(), count)
        # The same page, now with a time that's there.
        response, _ = self.send(client, self.mine, "move", response)
        self.assertEqual(response.status_code, 302)

    def test_what_is_made_up(self):
        before = self.state(self.mine, self.his)
        client = self.visitor("nora")
        page = self.look(client, self.mine)
        start = Forms(page).of("move")["options"][1]
        for changes in [
            {"action": "refund"},
            {"action": ""},
            {"action": "__class__"},
            {"start": ""},
            {"start": "2001-01-02T10:00:00+00:00"},
            {"start": timezone.localtime(self.his.starts).isoformat()},
            {"start": start.replace(":00+", ":07+")},
            {"seen": ""},
            {"seen": self.his.seen},
            {"block": "x"},
            {"leave_empty": "x"},
            {"wish": "x" * 501},
        ]:
            with self.subTest(changes=changes):
                sent = {"start": start, **changes}
                sent = {**Forms(page).of("move")["fields"], **sent}
                response = client.post(f"{self.page}?booking={self.mine.pk}", sent)
                self.assertIn(response.status_code, (200, 422))
                self.assertEqual(self.state(self.mine, self.his), before)
        extra = {"status": "done", "price": "1", "customer": self.tomas.pk, "note": "x"}
        self.send(client, self.mine, "move", **extra)
        self.mine.refresh_from_db()
        self.assertEqual((self.mine.status, self.mine.price), ("booked", self.mine.service.price))
        self.assertEqual((self.mine.customer, self.mine.note), (self.nora, "Always pays in coins."))

    def test_forms_need_the_token(self):
        client = Client(HTTP_HOST=HOST, enforce_csrf_checks=True)
        client.force_login(self.nora)
        response, _ = self.send(client, self.mine, "cancel", csrfmiddlewaretoken="")
        self.assertEqual(response.status_code, 403)
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.status, "booked")

    def test_cancelling_twice(self):
        client = self.visitor("nora")
        page = self.look(client, self.mine)
        with self.captureOnCommitCallbacks(execute=True):
            first, _ = self.send(client, self.mine, "cancel", page)
            second, _ = self.send(client, self.mine, "cancel", page)
        self.assertEqual(first.status_code, 302)
        self.assertContains(second, "cancelled already", status_code=422)
        self.assertIsNone(Forms(second).of("cancel"))
        self.assertIsNone(Forms(second).of("move"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual([e.kind for e in self.mine.events.all()], ["booked", "cancelled"])
        self.assertFalse(Quarter.objects.filter(booking=self.mine).exists())

    def test_staff_change_it_meanwhile(self):
        """What they decide about has to be what they saw. Then they can decide again."""
        client = self.visitor("nora")
        for action in ["cancel", "move"]:
            with self.subTest(action=action):
                page = self.look(client, self.mine)
                self.mine.refresh_from_db()
                days = offered(
                    self.mine.service, [self.mine.stylist], timezone.localdate(), last_day()
                )
                self.mine.starts = [time for times in days.values() for time in times][-1]
                if action == "move":
                    self.mine.starts -= timedelta(hours=1)
                self.mine.save()
                before = self.state()
                typed = {"wish": "Kept"} if action == "move" else {}
                response, _ = self.send(client, self.mine, action, page, **typed)
                self.assertContains(response, "has changed since", status_code=422)
                self.assertEqual(self.state(), before)
                if typed:
                    self.assertContains(response, "Kept", status_code=422)
        response, _ = self.send(client, self.mine, "cancel", response)
        self.assertEqual(response.status_code, 302)

    def test_too_late(self):
        client = self.visitor("nora")
        page = self.look(client, self.mine)
        soon = timezone.now() + timedelta(hours=2)
        Booking.objects.filter(pk=self.mine.pk).update(starts=soon, ends=soon + timedelta(hours=1))
        response, _ = self.send(client, self.mine, "cancel", page)
        self.assertContains(response, "Please call us", status_code=422)
        self.assertIsNone(Forms(response).of("cancel"))
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.status, "booked")

    def test_a_later_week(self):
        client = self.visitor("nora")
        day = timezone.localdate() + timedelta(days=30)
        page = client.get(self.page, {"booking": self.mine.pk, "day": day.isoformat()})
        options = Forms(page).of("move")["options"][1:]
        self.assertTrue(options)
        self.assertGreaterEqual(min(options)[:10], day.isoformat())
        self.assertEqual(client.get(self.page, {"day": "x"}, follow=True).status_code, 200)

    # What editors do

    def test_the_preview_and_what_is_stored(self):
        page = ContentPage.objects.get(slug="your-visits")
        self.log_in("admin")
        # Even the preview of somebody who has bookings.
        Booking.objects.filter(pk=self.mine.pk).update(customer=User.objects.get(username="admin"))
        request = RequestFactory().get(self.page, headers={"host": HOST})
        request.user, request.session = User.objects.get(username="admin"), self.client.session
        shown = page.make_preview_request(request, page.default_preview_mode).render().content
        self.assertIn(b"An example. Each customer sees their own.", shown)
        for secret in ["Dry cut", "Nora", f"booking={self.mine.pk}"]:
            self.assertNotIn(secret.encode(), shown)
        self.look(self.client, self.mine)
        copy = page.copy(update_attrs={"slug": "copy", "title": "Copy"})
        for one in [page, copy]:
            one.save_revision().publish()
            stored = str(one.latest_revision.content) + str(one.body.raw_data)
            for secret in ["Dry cut", "Nora", self.mine.code, "/appointment/link/"]:
                self.assertNotIn(secret, stored)
        self.assertContains(self.visitor("nora").get(copy.url, follow=True), "Dry cut")
        self.assertNotContains(self.visitor().get(copy.url), "Dry cut")

    def test_two_on_a_page(self):
        page = ContentPage.objects.get(slug="your-visits")
        page.body = [("appointment", {"heading": "One"}), ("appointment", {"heading": "Two"})]
        page.save_revision().publish()
        first, second = (block.id for block in ContentPage.objects.get(pk=page.pk).body)
        client = self.visitor("nora")
        found = self.look(client, self.mine)
        ids = re.findall(r'\bid="([^"]+)"', found.content.decode())
        self.assertEqual(len(ids), len(set(ids)))
        response, _ = self.send(client, self.mine, "move", found, 1, start="x", wish="Only here")
        self.assertEqual(response.status_code, 422)
        moves = [Forms(response).of("move", number)["fields"] for number in (0, 1)]
        self.assertEqual([move["block"] for move in moves], [first, second])
        self.assertEqual([move["wish"].strip() for move in moves], ["", "Only here"])
        self.assertEqual(response.content.decode().count("That time is taken now"), 1)
        response, _ = self.send(client, self.mine, "move", response, 1)
        self.assertTrue(response["Location"].endswith(f"#block-{second}"))

    def test_a_page_that_forgets_the_mixin(self):
        """An error for us, and never a page that a cache could give to somebody else."""
        page = ContentPage.objects.get(slug="your-visits")
        request = RequestFactory().get(self.page)
        with self.assertRaises(ImproperlyConfigured):
            page.body[0].block.get_records(page.body[0].value, request)


class AtOnceTests(Portal, TransactionTestCase):
    """Real requests at the same moment, with a connection to the database each."""

    serialized_rollback = True  # Wagtail's first page comes from a migration.

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        change = override_settings(DEBUG=True)
        change.enable()
        self.addCleanup(change.disable)
        # The tests before this one have emptied the database, also of what migrations put there.
        call_command("seed_salon", stdout=StringIO())
        call_command("seed_website", stdout=StringIO())
        self.find_people()

    def at_once(self, *jobs):
        barrier, results = Barrier(len(jobs)), [None] * len(jobs)

        def run(number, job):
            try:
                connection.ensure_connection()
                barrier.wait(10)
                results[number] = job()
            except Exception as error:
                results[number] = error
            finally:
                connection.close()

        threads = [Thread(target=run, args=pair) for pair in enumerate(jobs)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        return results

    def test_two_customers_want_one_time(self):
        """Both are shown it, and both press. One has it, the other has what they had."""
        Booking.objects.filter(pk=self.his.pk).update(
            stylist=self.mine.stylist, service=self.mine.service
        )
        jobs, starts = [], []
        for name, booking in [("nora", self.mine), ("tomas", self.his)]:
            client = self.visitor(name)
            form = Forms(self.look(client, booking)).of("move")
            starts.append(form["options"][1:])
            jobs.append((client, booking, form["fields"]))
        both = next(start for start in starts[0] if start in starts[1])
        before = {booking.pk: booking.starts for _, booking, _ in jobs}
        results = self.at_once(
            *[
                lambda c=client, b=booking, f=fields: c.post(
                    f"{self.page}?booking={b.pk}", {**f, "start": both, "wish": "Mine"}
                )
                for client, booking, fields in jobs
            ]
        )
        self.assertEqual(sorted(r.status_code for r in results), [302, 422], results)
        lost = next(n for n, r in enumerate(results) if r.status_code == 422)
        self.assertContains(results[lost], "That time is taken now", status_code=422)
        self.assertContains(results[lost], "Mine", status_code=422)
        loser = Booking.objects.get(pk=jobs[lost][1].pk)
        winner = Booking.objects.get(pk=jobs[1 - lost][1].pk)
        self.assertEqual(loser.starts, before[loser.pk])
        self.assertEqual(timezone.localtime(winner.starts).isoformat(), both)
        for booking in [loser, winner]:
            self.assertEqual(booking.quarters.count(), booking.minutes // 15)
        self.assertEqual(len(mail.outbox), 1)

    def test_five_times_cancel(self):
        client = self.visitor("nora")
        fields = Forms(self.look(client, self.mine)).of("cancel")["fields"]
        clients = [self.visitor("nora") for _ in range(5)]
        address = f"{self.page}?booking={self.mine.pk}"
        results = self.at_once(*[lambda c=c: c.post(address, fields) for c in clients])
        self.assertEqual(sorted(r.status_code for r in results), [302] + [422] * 4, results)
        self.assertEqual(self.mine.events.filter(kind="cancelled").count(), 1)
        self.assertEqual(AccessEntry.objects.filter(what="cancel").count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_a_link_is_stopped_while_it_is_used(self):
        """Whoever is first, there's no change after it was stopped."""
        for _ in range(3):
            client, _, _ = self.with_link(self.second)
            fields = Forms(self.look(client, self.second)).of("cancel")["fields"]
            address = f"{self.page}?booking={self.second.pk}"
            results = self.at_once(
                lambda c=client, a=address, f=fields: c.post(a, f),
                lambda: access.stop_links(self.second),
            )
            self.assertIn(results[0].status_code, (200, 302, 422), results)
            self.assertIsNone(results[1])
            whats = AccessEntry.objects.filter(what__in=["cancel", "revoked"]).order_by("pk")
            whats = [entry.what for entry in whats]
            self.assertIn(whats, (["revoked"], ["cancel", "revoked"]))
            AccessEntry.objects.all().delete()
            self.second.refresh_from_db()
            self.second.status = "booked"
            self.second.save()

    def test_stopped_between_the_page_and_the_lock(self):
        """The narrowest moment, on purpose: it was fine when the request began."""
        client, _, _ = self.with_link(self.mine)
        fields = Forms(self.look(client, self.mine)).of("cancel")["fields"]
        hold = actions.hold

        def stopped_first(booking, *args):
            booking.links.revoke()
            return hold(booking, *args)

        with mock.patch.object(actions, "hold", stopped_first):
            response = client.post(f"{self.page}?booking={self.mine.pk}", fields)
        self.assertContains(response, "doesn’t work any more", status_code=422)
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.status, "booked")
