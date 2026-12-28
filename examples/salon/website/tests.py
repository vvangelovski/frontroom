import re
from datetime import timedelta

from django.core import mail
from django.test import Client, TestCase
from django.utils import timezone

from frontroom.testing import HOST, GeneralChecks, SiteChecks
from salon.models import Booking, Service, Stylist
from salon.times import able, last_day, offered

SEEDS = ["seed_salon", "seed_website"]


class Checks(GeneralChecks, TestCase):
    seeds = SEEDS
    roles = {
        "admin": ["/cms/", "/data/"],
        "desk": ["/data/"],
        "ivo": ["/data/"],
        "writer": ["/cms/"],
    }
    hidden = [
        "Keratin trial",
        "Kit Trainee",
        "Root canal",
        "Gustav Holm",
        "555 0107",
        "555 0117",
    ]


class WebsiteTests(SiteChecks, TestCase):
    """From the outside: what strangers send, and what they get back."""

    seeds = SEEDS

    def setUp(self):
        super().setUp()
        self.service = Service.objects.get(slug="wash-and-cut")
        self.starts = self.free()
        self.sent = {
            "name": "Gita Rao",
            "email": "gita@example.com",
            "phone": "",
            "wish": "Short at the back",
        }

    def free(self):
        """Free times at least three days ahead: [(start, stylists)]."""
        first = timezone.localdate() + timedelta(days=3)
        days = offered(self.service, able(self.service), first, last_day())
        return [pair for times in days.values() for pair in times.items()]

    def address(self, start, stylist=None, slug="wash-and-cut"):
        time = timezone.localtime(start).strftime("%Y-%m-%dT%H:%M")
        return f"/book/{slug}/?time={time}" + (f"&stylist={stylist.slug}" if stylist else "")

    def ask(self, start, stylist=None, **changes):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                self.address(start, stylist), {**self.sent, **changes}, follow=True
            )

    def test_book_move_and_cancel(self):
        (start, _), (later, _) = self.starts[0], self.starts[-1]
        page = self.ask(start)
        booking = Booking.objects.get(name="Gita Rao")
        self.assertEqual(page.request["PATH_INFO"], booking.get_absolute_url())
        self.assertEqual((booking.starts, booking.status), (start, "booked"))
        self.assertTrue(booking.is_online)
        link = re.search(r"http://localhost:8000(/appointment/link/\S+)", mail.outbox[0].body)
        self.assertContains(Client(HTTP_HOST=HOST).get(link[1], follow=True), "Wash and cut")
        self.assertNotIn(booking.code, mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, ["gita@example.com"])

        time = timezone.localtime(later).strftime("%Y-%m-%dT%H:%M")
        with self.captureOnCommitCallbacks(execute=True):
            page = self.client.post(f"{booking.get_absolute_url()}move/?time={time}", follow=True)
        booking.refresh_from_db()
        self.assertEqual(booking.starts, later)
        self.assertIn("is now on", mail.outbox[1].subject)

        with self.captureOnCommitCallbacks(execute=True):
            page = self.client.post(booking.get_absolute_url(), follow=True)
        self.assertContains(page, "Cancelled")
        booking.refresh_from_db()
        self.assertEqual(booking.status, "cancelled")
        self.assertIn("is cancelled", mail.outbox[2].subject)
        self.assertFalse(booking.quarters.exists())
        # Once it's cancelled, both do nothing.
        self.assertEqual(self.client.post(booking.get_absolute_url()).status_code, 422)
        page = self.client.get(f"{booking.get_absolute_url()}move/", follow=True)
        self.assertEqual(page.request["PATH_INFO"], booking.get_absolute_url())

    def test_a_time_that_is_gone(self):
        start, stylists = self.starts[0]
        self.assertEqual(self.ask(start, stylists[0]).status_code, 200)
        page = self.ask(start, stylists[0], name="Second One")
        self.assertContains(page, "Somebody was faster", status_code=422)
        self.assertFalse(Booking.objects.filter(name="Second One").exists())

    def test_what_is_refused(self):
        start = self.starts[0][0]
        before = Booking.objects.count()
        for changes in [
            {"name": ""},
            {"email": "x"},
            {"email": ""},
            {"leave_empty": "x"},
            {"wish": "x" * 501},
        ]:
            with self.subTest(changes=changes):
                self.assertEqual(self.ask(start, **changes).status_code, 422)
        for time in [
            "",
            "x",
            "2001-01-02T10:00",
            "9999-12-31T23:45",
            "0001-01-01T00:00",
            timezone.localtime(start).strftime("%Y-%m-%dT%H:07"),
            timezone.localtime(start).strftime("%Y-%m-%dT03:00"),
            timezone.localtime().strftime("%Y-%m-%dT%H:%M"),
        ]:
            with self.subTest(time=time):
                address = f"/book/wash-and-cut/?time={time}"
                self.assertEqual(self.client.get(address).status_code, 200)
                self.assertEqual(self.client.post(address, self.sent).status_code, 422)
        self.assertEqual(Booking.objects.count(), before)

    def test_fields_that_are_not_theirs(self):
        self.ask(self.starts[0][0], status="done", price="1", minutes="15", note="x", code="abc")
        booking = Booking.objects.get(name="Gita Rao")
        self.assertEqual(
            (booking.status, booking.price, booking.minutes, booking.note),
            ("booked", self.service.price, self.service.minutes, ""),
        )

    def test_what_is_not_on_the_website(self):
        self.assertEqual(self.client.get("/book/keratin-trial/").status_code, 404)
        start = self.starts[0][0]
        page = self.client.get(self.address(start, slug="blow-dry") + "&stylist=kit-trainee")
        self.assertNotContains(page, "Kit Trainee")
        # Nobody left who does it: the service isn't offered any more.
        Stylist.objects.update(is_listed=False)
        self.assertEqual(self.client.get("/book/wash-and-cut/").status_code, 404)
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_too_late_to_change(self):
        self.ask(self.starts[0][0])
        booking = Booking.objects.get(name="Gita Rao")
        soon = timezone.now() + timedelta(hours=2)
        Booking.objects.filter(pk=booking.pk).update(starts=soon)
        self.assertContains(self.client.get(booking.get_absolute_url()), "less than three hours")
        self.assertEqual(self.client.post(booking.get_absolute_url()).status_code, 422)
        booking.refresh_from_db()
        self.assertEqual(booking.status, "booked")

    def test_somebody_elses_booking(self):
        number = Booking.objects.first().pk
        for code in [str(number), "x" * 24]:
            self.assertEqual(self.client.get(f"/bookings/{code}/").status_code, 404)
            self.assertEqual(self.client.get(f"/bookings/{code}/move/").status_code, 404)

    def test_addresses_that_make_no_sense(self):
        for query in ["day=x", "day=9999-12-31", "day=2001-01-01", "stylist=x", "day=&time="]:
            with self.subTest(query=query):
                self.assertEqual(self.client.get(f"/book/roots/?{query}").status_code, 200)
