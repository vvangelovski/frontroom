from datetime import UTC, date, datetime, time, timedelta
from io import StringIO
from itertools import pairwise
from threading import Barrier, Thread
from unittest import mock

from django.core import mail
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from frontroom.testing import SiteChecks

from . import booking as actions
from .management.commands.send_reminders import Command
from .models import QUARTER, Booking, Hours, Quarter, Service, Stylist, Taken, TimeOff
from .times import Plan, able, at, offered


def make_salon(names=("Ana",), minutes=60):
    service = Service.objects.create(name="Cut", slug="cut", minutes=minutes, price=30)
    stylists = []
    for name in names:
        stylist = Stylist.objects.create(name=name, slug=name.lower())
        stylist.services.add(service)
        for day in range(7):
            Hours.objects.create(stylist=stylist, weekday=day, starts=time(9), ends=time(12))
            Hours.objects.create(stylist=stylist, weekday=day, starts=time(13), ends=time(17))
        stylists.append(stylist)
    return service, stylists


def ahead(days, clock):
    return at(timezone.localdate() + timedelta(days=days), clock)


def make(service, stylist, start, **more):
    more = {"name": "Somebody", "email": "somebody@example.com", **more}
    return Booking.objects.create(service=service, stylist=stylist, starts=start, **more)


class TimesTests(TestCase):
    def setUp(self):
        self.service, (self.ana,) = make_salon()
        self.day = timezone.localdate() + timedelta(days=5)

    def clocks(self, day=None):
        day = day or self.day
        times = offered(self.service, able(self.service), day, day)[day]
        return [f"{timezone.localtime(t):%H:%M}" for t in times]

    def test_hours_and_the_break(self):
        found = self.clocks()
        self.assertEqual((found[0], found[-1]), ("09:00", "16:00"))
        self.assertIn("11:00", found)
        self.assertNotIn("11:15", found)  # It would go on in the break.
        self.assertNotIn("12:00", found)

    def test_around_a_booking(self):
        make(self.service, self.ana, at(self.day, time(10)))
        found = self.clocks()
        self.assertIn("09:00", found)
        self.assertNotIn("09:15", found)
        self.assertNotIn("10:45", found)
        self.assertIn("11:00", found)

    def test_time_off_of_one_and_of_all(self):
        off = TimeOff.objects.create(
            stylist=self.ana, starts=at(self.day, time(9, 10)), ends=at(self.day, time(13, 5))
        )
        self.assertEqual(self.clocks()[0], "13:15")
        off.delete()
        TimeOff.objects.create(starts=at(self.day, time()), ends=at(self.day, time(23)))
        self.assertEqual(self.clocks(), [])

    def test_notice_and_how_far_ahead(self):
        now = datetime.combine(self.day, time(10, 5), tzinfo=timezone.get_current_timezone())
        with mock.patch("django.utils.timezone.now", return_value=now):
            self.assertEqual(self.clocks()[0], "13:00")
            self.assertEqual(
                offered(
                    self.service,
                    [self.ana],
                    self.day + timedelta(61),
                    self.day + timedelta(70),
                ),
                {},
            )

    def test_the_days_when_the_clocks_change(self):
        """In Lisbon, 29 March 2026 has 23 hours and 25 October has 25."""
        Hours.objects.all().delete()
        Hours.objects.create(stylist=self.ana, weekday=6, starts=time(0), ends=time(5))
        for day, count in [(date(2026, 3, 29), 16), (date(2026, 10, 25), 24)]:
            quarters = Plan([self.ana], day, day).working(self.ana, day)
            self.assertEqual(len(quarters), count)
            self.assertEqual({b - a for a, b in pairwise(quarters)}, {QUARTER})
        self.assertEqual(at(date(2026, 3, 28), time(9)).hour, 9)
        self.assertEqual(at(date(2026, 3, 29), time(9)).hour, 8)

    def test_a_booking_through_the_change_of_the_clocks(self):
        start = at(date(2027, 3, 28), time(0, 30))
        found = make(self.service, self.ana, timezone.localtime(start))
        self.assertEqual(found.ends - start, timedelta(hours=1))
        quarters = [q.starts for q in found.quarters.all()]
        self.assertEqual(quarters, [start + QUARTER * n for n in range(4)])
        self.assertEqual(quarters[0].tzinfo, UTC)


class BookingTests(TestCase):
    def setUp(self):
        self.service, (self.ana, self.ben) = make_salon(("Ana", "Ben"))
        self.start = ahead(5, time(10))

    def book(self, start=None, stylist=None, name="Gita"):
        return actions.book(
            self.service, start or self.start, stylist, name=name, email="g@example.com"
        )

    def test_the_database_refuses_an_overlap_whoever_saves(self):
        make(self.service, self.ana, self.start)
        for minutes in [-45, -15, 0, 15, 45]:
            with self.subTest(minutes=minutes), self.assertRaises(Taken):
                make(self.service, self.ana, self.start + timedelta(minutes=minutes))
        self.assertEqual(Booking.objects.count(), 1)
        make(self.service, self.ana, self.start + timedelta(minutes=60))
        make(self.service, self.ana, self.start - timedelta(minutes=60))

    def test_anyone_takes_whoever_is_free(self):
        self.assertEqual({self.book().stylist, self.book().stylist}, {self.ana, self.ben})
        with self.assertRaises(Taken):
            self.book()

    def test_a_move_that_fails_keeps_the_old_time(self):
        mine = self.book(stylist=self.ana)
        later = ahead(6, time(10))
        self.book(later, self.ana)
        # The check beforehand is skipped, as if somebody took it right after.
        as_if_free = mock.patch.object(actions, "candidates", return_value=[self.ana])
        with as_if_free, self.assertRaises(Taken):
            actions.move(mine, later, self.ana)
        mine.refresh_from_db()
        self.assertEqual(mine.starts, self.start)
        self.assertEqual(mine.quarters.count(), 4)

    def test_a_move_by_a_quarter_of_an_hour(self):
        """It overlaps only with itself."""
        mine = self.book(stylist=self.ana)
        moved = actions.move(mine, self.start + QUARTER, self.ana)
        self.assertEqual(moved.quarters.first().starts, self.start + QUARTER)
        self.assertEqual(Quarter.objects.count(), 4)

    def test_a_cancelled_time_is_free_and_can_be_lost(self):
        mine = self.book(stylist=self.ana)
        actions.cancel(mine)
        other = self.book(stylist=self.ana, name="Other")
        with self.assertRaises(Taken):
            actions.step(mine, "booked", ["cancelled"])
        mine.refresh_from_db()
        self.assertEqual(mine.status, "cancelled")
        self.assertEqual(other.quarters.count(), 4)

    def test_an_email_that_fails_does_not_undo_the_booking(self):
        with (
            mock.patch("salon.letters.send_mail", side_effect=OSError),
            self.assertLogs("salon.letters"),
            self.captureOnCommitCallbacks(execute=True),
        ):
            mine = self.book()
        self.assertTrue(Booking.objects.filter(pk=mine.pk).exists())

    def test_only_on_the_quarter(self):
        booking = Booking(
            service=self.service,
            stylist=self.ana,
            name="X",
            starts=self.start + timedelta(minutes=5),
        )
        with self.assertRaises(ValidationError):
            booking.full_clean()
        with self.assertRaises(ValueError):
            booking.save()


class ReminderTests(TestCase):
    def setUp(self):
        self.service, (self.ana,) = make_salon()
        now = timezone.now().replace(minute=0, second=0, microsecond=0)
        self.soon = now + timedelta(hours=20)

    def remind(self):
        call_command("send_reminders", stdout=StringIO())
        sent, mail.outbox = mail.outbox, []
        return [letter.to[0] for letter in sent]

    def test_each_time_once(self):
        mine = make(self.service, self.ana, self.soon)
        make(self.service, self.ana, self.soon + timedelta(days=2), email="later@example.com")
        make(self.service, self.ana, self.soon + timedelta(hours=1), email="")
        make(self.service, self.ana, self.soon, email="no@example.com", status="cancelled")
        self.assertEqual(self.remind(), ["somebody@example.com"])
        self.assertEqual(self.remind(), [])
        mine.refresh_from_db()
        mine.starts = self.soon + timedelta(hours=2)
        mine.save()
        self.assertEqual(self.remind(), ["somebody@example.com"])

    def test_a_reminder_that_fails_is_tried_again(self):
        make(self.service, self.ana, self.soon)
        with (
            mock.patch("salon.letters.send_mail", side_effect=OSError),
            self.assertLogs("salon.management.commands.send_reminders"),
        ):
            self.assertEqual(self.remind(), [])
        self.assertEqual(self.remind(), ["somebody@example.com"])


class AtOnceTests(TransactionTestCase):
    """Real threads with a connection each, all let go at the same moment."""

    def setUp(self):
        self.service, (self.ana, self.ben) = make_salon(("Ana", "Ben"))
        self.start = ahead(5, time(10))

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

    def check(self):
        """No two bookings of one stylist overlap, and each has all of its quarters."""
        held = list(Booking.objects.holding())
        for one in held:
            self.assertEqual(one.quarters.count(), one.minutes // 15)
            for other in held:
                if one.pk != other.pk and one.stylist_id == other.stylist_id:
                    self.assertFalse(one.starts < other.ends and other.starts < one.ends)

    def test_eight_people_want_the_same_time(self):
        def ask(number):
            # Not all the same start: these overlap in part, too.
            start = self.start + QUARTER * (number % 3)
            return lambda: actions.book(
                self.service, start, self.ana, name=f"P{number}", email="p@example.com"
            )

        for _ in range(5):
            Booking.objects.all().delete()
            results = self.at_once(*(ask(n) for n in range(8)))
            others = [r for r in results if not isinstance(r, Booking)]
            self.assertEqual(len(others), 7, results)
            self.assertTrue(all(isinstance(r, Taken) for r in others), results)
            self.check()

    def test_anyone_gets_the_second_stylist(self):
        def ask():
            return actions.book(self.service, self.start, name="P", email="p@example.com")

        results = self.at_once(ask, ask, ask)
        self.assertEqual(sum(isinstance(r, Booking) for r in results), 2, results)
        self.assertEqual(sum(isinstance(r, Taken) for r in results), 1, results)
        self.check()

    def test_two_people_move_into_each_others_day(self):
        """They mustn't wait for each other for ever, and nobody may lose a time."""
        later = self.start + timedelta(minutes=30)
        for _ in range(5):
            Booking.objects.all().delete()
            one = make(self.service, self.ana, self.start)
            two = make(self.service, self.ben, self.start)
            with mock.patch.object(
                actions, "candidates", side_effect=lambda s, start, stylist, b: [stylist]
            ):
                results = self.at_once(
                    lambda one=one: actions.move(one, later, self.ben),
                    lambda two=two: actions.move(two, later, self.ana),
                )
            self.assertTrue(all(isinstance(r, Booking | Taken) for r in results), results)
            self.assertEqual(Booking.objects.holding().count(), 2)
            self.check()

    def test_the_customer_moves_while_the_salon_cancels(self):
        for _ in range(5):
            Booking.objects.all().delete()
            mine = make(self.service, self.ana, self.start)
            self.at_once(
                lambda mine=mine: actions.move(mine, ahead(6, time(10)), self.ana),
                lambda mine=mine: actions.cancel(mine),
            )
            mine.refresh_from_db()
            self.assertEqual(mine.status, "cancelled")
            self.assertEqual(Quarter.objects.count(), 0)

    def test_two_processes_send_reminders(self):
        now = timezone.now().replace(minute=0, second=0, microsecond=0)
        for hour in range(5):
            make(self.service, self.ana, now + timedelta(hours=15 + hour))
        results = self.at_once(*[lambda: Command().remind()] * 4)
        self.assertEqual(sum(results), 5, results)
        self.assertEqual(len(mail.outbox), 5)


class DeskTests(SiteChecks, TestCase):
    seeds = ["seed_salon", "seed_website"]

    def setUp(self):
        super().setUp()
        self.log_in("desk")
        self.service = Service.objects.get(slug="fringe-trim")
        self.ivo = Stylist.objects.get(slug="ivo-marques")
        self.bea = Stylist.objects.get(slug="bea-rocha")
        self.day = timezone.localdate() + timedelta(days=40)  # The seeds have nothing there.
        while self.day.weekday() != 4 or (self.day.month, self.day.day) == (1, 1):
            self.day += timedelta(days=1)

    def post(self, stylist, clock, address="/data/salon/booking/add/", **changes):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                address,
                {
                    "service": self.service.pk,
                    "stylist": stylist.pk,
                    "starts_0": self.day.isoformat(),
                    "starts_1": clock,
                    "minutes": "",
                    "price": "",
                    "name": "Phone Caller",
                    "email": "",
                    "phone": "",
                    "wish": "",
                    "note": "",
                    **changes,
                },
                follow=True,
            )

    def test_a_booking_on_the_phone(self):
        self.post(self.ivo, "10:15")
        booking = Booking.objects.get(name="Phone Caller")
        self.assertEqual((booking.minutes, booking.price), (15, self.service.price))
        self.assertFalse(booking.is_online)
        page = self.post(self.ivo, "10:15", name="Next One")
        self.assertContains(page, "has somebody then", status_code=422)
        page = self.post(self.ivo, "10:20", name="Next One")
        self.assertContains(page, "quarter hour", status_code=422)
        roots = Service.objects.get(slug="roots")
        page = self.post(self.ivo, "11:00", name="Next One", service=roots.pk)
        self.assertContains(page, "doesn’t do", status_code=422)
        self.assertFalse(Booking.objects.filter(name="Next One").exists())
        # Outside of the hours is allowed, but it says so.
        self.assertContains(self.post(self.ivo, "20:00", name="Late One"), "at work all of")

    def test_moving_and_another_service(self):
        self.post(self.ivo, "10:15", email="caller@example.com")
        booking = Booking.objects.get(name="Phone Caller")
        address = f"/data/salon/booking/{booking.pk}/change/"
        self.assertIn("Your appointment on", mail.outbox[-1].subject)
        self.post(self.bea, "11:00", address, minutes=15, price=8, email="caller@example.com")
        booking.refresh_from_db()
        self.assertEqual(booking.stylist, self.bea)
        self.assertIn("is now on", mail.outbox[-1].subject)
        cut = Service.objects.get(slug="wash-and-cut")
        self.post(self.bea, "11:00", address, minutes=15, price=8, service=cut.pk)
        booking.refresh_from_db()
        self.assertEqual((booking.minutes, booking.price), (45, 38))
        self.assertEqual(booking.quarters.count(), 3)

    def test_the_buttons(self):
        self.post(self.ivo, "10:15")
        booking = Booking.objects.get(name="Phone Caller")
        self.press(booking, "Arrived")
        self.press(booking, "Done")
        self.assertEqual(booking.status, "done")
        self.assertEqual(set(self.buttons(booking)), {"Back to booked", "Stop private links"})
        self.press(booking, "Back to booked")
        self.press(booking, "Cancel the booking")
        self.assertEqual(booking.status, "cancelled")
        self.post(self.ivo, "10:15", name="Next One")
        self.press(booking, "Back to booked")
        self.assertEqual(booking.status, "cancelled")

    def test_the_board(self):
        address = f"/data/?day={self.day}"
        self.assertContains(self.client.get(address), "Free 09:00 to 12:30")
        self.post(self.ivo, "10:15")
        page = self.client.get(address)
        self.assertContains(page, "Phone Caller")
        self.assertContains(page, "Free 10:30 to 12:30")
        for day in ["x", "9999-12-31", "0001-01-01", ""]:
            self.assertEqual(self.client.get(f"/data/?day={day}").status_code, 200)

    def test_the_board_only_changes_when_something_does(self):
        address = f"/data/?day={self.day}"
        marks = {self.client.get(address).context["parts"][0].count for _ in range(2)}
        self.assertEqual(marks, {0})
        drawn = [
            self.client.get(address).content.decode().split('data-mark="')[1][:20] for _ in range(2)
        ]
        self.assertEqual(drawn[0], drawn[1])

    def test_a_stylist_sees_only_their_own(self):
        self.post(self.ivo, "10:15", name="Mine")
        self.post(self.bea, "10:15", name="Not Mine")
        mine, other = (Booking.objects.get(name=n) for n in ["Mine", "Not Mine"])
        self.log_in("ivo")
        page = self.client.get(f"/data/?day={self.day}")
        self.assertContains(page, "Mine")
        self.assertNotContains(page, "Not Mine")
        self.assertNotContains(page, "Bea Rocha")
        self.assertNotContains(self.client.get("/data/salon/booking/?q=Mine"), "Not Mine")
        address = reverse("admin:salon_booking_action", args=["row", "arrive", other.pk])
        self.client.post(address)
        other.refresh_from_db()
        self.assertEqual(other.status, "booked")
        self.press(mine, "Arrived")
        self.assertEqual(mine.status, "arrived")
        self.assertNotIn("Cancel the booking", self.buttons(mine))

    def test_time_off_names_who_has_to_be_called(self):
        self.post(self.ivo, "10:15")
        page = self.client.post(
            "/data/salon/timeoff/add/",
            {
                "stylist": self.ivo.pk,
                "starts_0": self.day.isoformat(),
                "starts_1": "09:00",
                "ends_0": self.day.isoformat(),
                "ends_1": "18:00",
                "reason": "Flu",
            },
            follow=True,
        )
        self.assertContains(page, "Phone Caller")
        self.assertContains(page, "move or cancel")
