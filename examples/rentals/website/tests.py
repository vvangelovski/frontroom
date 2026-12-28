from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from frontroom.testing import GeneralChecks, SiteChecks
from homes.models import Booking, Home

SEEDS = ["seed_rentals", "seed_website"]


class Checks(GeneralChecks, TestCase):
    seeds = SEEDS
    roles = {
        "admin": ["/cms/", "/data/"],
        "bookings": ["/data/"],
        "homes": ["/data/"],
        "cleaner": ["/data/"],
        "writer": ["/cms/"],
    }
    hidden = ["Rita Campos", "Shore Road", "4700", "/contracts/", "Mara Lindholm"]


class RentalTests(SiteChecks, TestCase):
    seeds = SEEDS

    def setUp(self):
        super().setUp()
        self.home = Home.objects.get(slug="pine-cabin")
        self.day = timezone.localdate() + timedelta(days=200)
        self.sent = {
            "arrival": self.day,
            "departure": self.day + timedelta(days=4),
            "people": 2,
            "name": "Gita Rao",
            "email": "gita@example.com",
        }

    def names(self, **query):
        page = self.client.get("/", query)
        return {home.name for home in page.context["records"]}

    def ask(self, **changes):
        return self.client.post("/homes/pine-cabin/", {**self.sent, **changes}, follow=True)

    def test_asking_for_a_home(self):
        dates = {"arrival": self.day, "departure": self.day + timedelta(days=4)}
        self.assertIn("Pine Cabin", self.names(**dates))
        page = self.ask(status="confirmed", price="1", paid="999")
        self.assertContains(page, "We have your request")
        booking = Booking.objects.get(guest__name="Gita Rao")
        self.assertEqual((booking.status, booking.paid), ("requested", 0))
        self.assertEqual(booking.price, booking.usual_price())
        self.assertNotIn("Pine Cabin", self.names(**dates))
        # Somebody can arrive on the day that others leave.
        self.assertIn(
            "Pine Cabin",
            self.names(arrival=booking.departure, departure=booking.departure + timedelta(days=2)),
        )
        self.log_in("bookings")
        address = f"/data/homes/booking/{booking.pk}/change/"
        self.assertContains(self.client.get(address), "Gita Rao")

    def test_what_is_refused(self):
        self.ask()
        before = Booking.objects.count()
        for changes in [
            {},  # Taken now.
            {"arrival": self.day - timedelta(days=2)},
            {"arrival": "2001-01-01"},
            {"departure": "9999-12-31"},
            {"departure": self.day},
            {"people": 4},
            {"arrival": self.day + timedelta(days=9), "departure": self.day + timedelta(days=10)},
        ]:
            with self.subTest(changes=changes):
                self.assertEqual(self.ask(**changes).status_code, 422)
        self.assertEqual(Booking.objects.count(), before)

    def test_two_people_ask_at_once(self):
        from website.forms import BookingForm

        slow = BookingForm(self.sent, home=self.home)
        self.assertTrue(slow.is_valid())
        self.ask()
        self.assertIsNone(slow.save())

    def test_a_home_that_is_not_listed(self):
        Home.objects.filter(pk=self.home.pk).update(is_listed=False)
        self.assertEqual(self.client.get("/homes/pine-cabin/").status_code, 404)
        self.assertNotIn("Pine Cabin", self.names())

    def test_somebody_elses_request(self):
        for token in ["1", "abc", "MQ:1tabcd:xyz"]:
            self.assertEqual(self.client.get(f"/requests/{token}/").status_code, 404)

    def test_searches_that_make_no_sense(self):
        for query in [
            {"arrival": "x"},
            {"arrival": self.day},
            {"arrival": self.day, "departure": "9999-12-31"},
            {"people": 10**20},
        ]:
            with self.subTest(query=query):
                self.assertEqual(self.client.get("/", query).status_code, 200)
                page = self.client.get("/homes/pine-cabin/", query)
                self.assertEqual(page.status_code, 200)
