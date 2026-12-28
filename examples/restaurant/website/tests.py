"""Each line under "Must hold" and "Must never show" in SPEC.md."""

import re
from datetime import datetime, timedelta
from decimal import Decimal
from io import StringIO
from threading import Barrier, Thread
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser, User
from django.core.management import call_command
from django.db import connection
from django.test import Client, RequestFactory, TestCase, TransactionTestCase, skipUnlessDBFeature
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from dining import service
from dining.models import BasketLine, Branch, Call, Dish, MenuItem, Order, Sitting, Table
from frontroom.testing import HOST, GeneralChecks, SiteChecks

from .models import ContentPage

SEEDS = ["seed_dining", "seed_website"]


class Checks(GeneralChecks, TestCase):
    seeds = SEEDS
    roles = {
        "admin": ["/cms/", "/data/"],
        "office": ["/data/"],
        "mill-manager": ["/data/"],
        "mill-waiter": ["/data/"],
        "mill-cook": ["/data/"],
        "writer": ["/cms/"],
    }
    hidden = ["Quince brandy", "Harbour", "070 555 012", "Noor", "Wim"]


class DiningChecks(SiteChecks):
    seeds = SEEDS

    def setUp(self):
        super().setUp()
        self.mill = Branch.objects.get(slug="old-mill")
        self.station = Branch.objects.get(slug="station")
        self.table = self.mill.tables.get(name="4")  # Open.
        self.closed = self.mill.tables.get(name="1")

    def item(self, name, branch=None):
        return MenuItem.objects.get(branch=branch or self.mill, dish__name=name)

    def add(self, place, name, times=1, client=None):
        branch = place if isinstance(place, Branch) else place.branch
        change = f"{self.item(name, branch).pk}:1"
        for _ in range(times):
            page = (client or self.client).post(
                f"{place.get_absolute_url()}basket/", {"change": change}, follow=True
            )
        return page

    def send(self, place, client=None, **data):
        return (client or self.client).post(f"{place.get_absolute_url()}order/", data, follow=True)

    def pick_up(self, **changes):
        self.add(self.station, "Coffee")
        return self.send(self.station, **{"name": "Gita Rao", "phone": "070 123 456", **changes})

    def do(self, step, obj, branch=None, back="kitchen"):
        address = reverse("do", args=[(branch or self.mill).slug])
        return self.client.post(address, {"do": f"{step}:{obj.pk}", "back": back}, follow=True)

    def newest(self):
        return Order.objects.order_by("-pk").first()


class TableTests(DiningChecks, TestCase):
    def test_from_the_table_to_the_bill(self):
        before = service.bill(service.open_sitting(self.table))
        self.add(self.table, "Shopska", 2)
        page = self.send(self.table)
        order = self.newest()
        self.assertContains(page, f"Order {order.number} is at the kitchen")
        self.assertEqual([str(line) for line in order.lines.all()], ["2 × Shopska"])
        guest = self.client
        self.log_in("mill-cook")
        self.do("start", order)
        self.assertContains(guest.get(order.get_absolute_url()), "Being cooked")
        self.do("ready", order)
        self.log_in("mill-waiter")
        page = self.do("close", self.table, back="floor")
        self.assertContains(page, "still waits for order")
        for waiting in Order.objects.filter(branch=self.mill, sitting__table=self.table).exclude(
            status="done"
        ):
            Order.objects.filter(pk=waiting.pk).update(status="ready")
            self.do("done", waiting, back="floor")
        self.assertEqual(service.bill(service.open_sitting(self.table)), before + Decimal("9.60"))
        self.do("close", self.table, back="floor")
        self.assertIsNone(service.open_sitting(self.table))
        self.assertContains(guest.get(self.table.get_absolute_url()), "isn’t open yet")

    def test_a_table_that_is_not_open(self):
        page = self.client.get(self.closed.get_absolute_url())
        self.assertNotContains(page, 'name="change"')
        self.assertNotContains(page, "Call a waiter")
        self.add(self.closed, "Shopska")
        self.send(self.closed)
        self.client.post(f"{self.closed.get_absolute_url()}call/", {"kind": "waiter"})
        self.assertFalse(BasketLine.objects.filter(place=self.closed.code).exists())
        self.assertFalse(Order.objects.filter(sitting__table=self.closed, status="new").exists())
        self.assertFalse(Call.objects.filter(sitting__table=self.closed).exists())

    def test_closing_stops_what_was_chosen(self):
        table = self.mill.tables.get(name="Garden 1")
        self.add(table, "Shopska")
        count = Order.objects.count()
        service.close_table(table, User.objects.get(username="mill-waiter"))
        self.send(table)
        self.assertEqual(Order.objects.count(), count)

    def test_the_next_guests_do_not_see_the_last_ones(self):
        old = service.open_sitting(self.table)
        numbers = [o.number for o in old.orders.all()]
        old.orders.update(status="done")
        waiter = User.objects.get(username="mill-waiter")
        service.close_table(self.table, waiter)
        service.open_table(self.table, waiter)
        page = self.client.get(self.table.get_absolute_url())
        for number in numbers:
            self.assertNotContains(page, f"Order {number}")

    def test_other_tables_stay_apart(self):
        page = self.client.get(self.table.get_absolute_url())
        self.assertContains(page, "Ordered at this table")
        self.assertNotContains(page, "2 × Shopska")  # Of table 2.

    def test_sold_out_before_and_after_choosing(self):
        self.assertContains(self.add(self.table, "Baked apple"), "sold out")
        self.assertFalse(BasketLine.objects.filter(owner__gt="", item__dish__name="Baked apple"))
        self.add(self.table, "Shopska")
        self.add(self.table, "Coffee")
        count = Order.objects.count()
        MenuItem.objects.filter(pk=self.item("Shopska").pk).update(is_sold_out=True)
        page = self.send(self.table)
        self.assertContains(page, "Just sold out: Shopska", status_code=422)
        self.assertEqual(Order.objects.count(), count)
        # Take it off, and the rest goes.
        change = f"{self.item('Shopska').pk}:-1"
        self.client.post(
            f"{self.table.get_absolute_url()}basket/", {"change": change, "back": "order"}
        )
        self.send(self.table)
        self.assertEqual([str(x) for x in self.newest().lines.all()], ["1 × Coffee"])

    def test_the_price_is_ours_and_stays(self):
        self.add(self.table, "Coffee")
        self.send(self.table, price="0.01", total="0", status="done")
        order = self.newest()
        self.assertEqual((order.status, order.lines.get().price), ("new", Decimal("1.60")))
        Dish.objects.filter(name="Coffee").update(price="9.00")
        self.assertEqual(Order.objects.with_total().get(pk=order.pk).total, Decimal("1.60"))
        self.assertEqual(MenuItem.objects.public().get(pk=self.item("Coffee").pk).price_here, 9)
        there = self.item("Coffee", self.station)
        self.assertEqual(MenuItem.objects.public().get(pk=there.pk).price_here, Decimal("2.10"))

    def test_sending_twice_makes_one_order(self):
        self.add(self.table, "Coffee")
        count = Order.objects.count()
        self.send(self.table)
        self.send(self.table)
        self.assertEqual(Order.objects.count(), count + 1)

    def test_calling_ten_times_is_one_call(self):
        address = f"{self.table.get_absolute_url()}call/"
        for _ in range(10):
            page = self.client.post(address, {"kind": "bill"}, follow=True)
        self.assertContains(page, "bringing the bill")
        call = Call.objects.get(sitting__table=self.table)
        self.log_in("mill-waiter")
        self.do("answer", call, back="floor")
        self.assertNotContains(self.client.get(self.table.get_absolute_url()), "bringing the bill")

    def test_limits(self):
        self.add(self.table, "Coffee", service.MOST_OF_ONE + 3)
        self.assertEqual(BasketLine.objects.get().quantity, service.MOST_OF_ONE)
        BasketLine.objects.update(quantity=service.MOST_IN_ORDER + 1)
        self.assertContains(self.send(self.table), "Please talk to us", status_code=422)
        BasketLine.objects.all().delete()
        for _ in range(service.MOST_WAITING_AT_TABLE + 3):
            self.add(self.table, "Coffee")
            self.send(self.table)
        waiting = Order.objects.at_work().filter(sitting__table=self.table)
        self.assertEqual(waiting.count(), service.MOST_WAITING_AT_TABLE)

    def test_odd_things_that_people_post(self):
        address = f"{self.table.get_absolute_url()}basket/"
        hidden = MenuItem.objects.get(dish__name="Quince brandy")
        elsewhere = self.item("Coffee", self.station)
        for change in [
            "",
            ":",
            "x:1",
            "1:99",
            "9" * 30 + ":1",
            "²:1",
            f"{hidden.pk}:1",
            f"{elsewhere.pk}:1",
        ]:
            with self.subTest(change=change):
                self.assertIn(self.client.post(address, {"change": change}).status_code, (302, 404))
        self.assertFalse(BasketLine.objects.exists())
        call = self.client.post(f"{self.table.get_absolute_url()}call/", {"kind": "taxi"})
        self.assertEqual(call.status_code, 404)

    def test_a_remark_is_kept_and_escaped(self):
        self.add(self.table, "Coffee")
        line = BasketLine.objects.get()
        basket = f"{self.table.get_absolute_url()}basket/"
        data = {f"remark-{line.pk}": "<b>no sugar</b>", "change": f"{line.item_id}:1"}
        page = self.client.post(basket, {**data, "back": "order"}, follow=True)
        self.assertContains(page, "&lt;b&gt;no sugar&lt;/b&gt;")
        self.send(self.table)
        self.assertEqual(self.newest().lines.get().remark, "<b>no sugar</b>")
        self.log_in("mill-cook")
        page = self.client.get(reverse("kitchen", args=["old-mill"]))
        self.assertContains(page, "&lt;b&gt;no sugar&lt;/b&gt;")

    def test_a_new_code_ends_the_old_card(self):
        old = self.table.get_absolute_url()
        self.log_in("mill-manager")
        self.press(self.table, "New QR code")
        self.assertEqual(self.client.get(old).status_code, 404)
        self.assertEqual(self.client.get(self.table.get_absolute_url()).status_code, 200)


class PickupTests(DiningChecks, TestCase):
    def test_from_the_menu_to_the_counter(self):
        page = self.pick_up()
        order = self.newest()
        self.assertEqual(page.request["PATH_INFO"], order.get_absolute_url())
        self.assertEqual((order.name, order.sitting), ("Gita Rao", None))
        self.assertGreater(order.pickup_at, timezone.now() + timedelta(minutes=14))
        # Somebody else with the address sees no name.
        stranger = Client(HTTP_HOST=HOST).get(order.get_absolute_url())
        self.assertNotContains(stranger, "Gita")
        self.assertNotContains(stranger, "070 123")
        self.log_in("station-manager")
        for step in ["start", "ready", "done"]:
            self.do(step, order, self.station)
        order.refresh_from_db()
        self.assertEqual(order.status, "done")

    def test_a_guests_own_orders(self):
        """The block in a page that editors write, beside the page of each order."""
        self.pick_up()
        first = self.newest()
        self.add(self.table, "Coffee")
        self.send(self.table)
        second = self.newest()
        self.assertNotEqual(first, second)
        page = self.client.get("/how-it-works/")
        for order in [first, second]:
            self.assertContains(page, order.get_absolute_url())
        self.assertContains(page, "In line at the kitchen", 2)
        for secret in ["Gita", "070 123", first.owner]:
            self.assertNotContains(page, secret)
        self.assertIn("no-store", page["Cache-Control"])
        # Somebody else at the same table has a list of their own, as before with the baskets.
        stranger = Client(HTTP_HOST=HOST)
        stranger.get(first.get_absolute_url())
        self.assertNotContains(stranger.get("/how-it-works/"), first.get_absolute_url())
        # Orders without a mark, such as those of the seeds, are nobody's.
        Order.objects.filter(pk=first.pk).update(owner="")
        self.assertNotContains(stranger.get("/how-it-works/"), first.get_absolute_url())
        Order.objects.filter(pk=second.pk).update(created=timezone.now() - timedelta(days=2))
        self.assertContains(self.client.get("/how-it-works/"), "Nothing in the last day")

    def test_the_preview_has_no_orders(self):
        self.pick_up()
        page = ContentPage.objects.get(slug="how-it-works")
        request = RequestFactory().get("/how-it-works/", headers={"host": HOST})
        request.user, request.session = AnonymousUser(), self.client.session
        shown = page.make_preview_request(request, page.default_preview_mode).render().content
        self.assertIn(b"An example. Each guest sees their own.", shown)
        self.assertNotIn(self.newest().code.encode(), shown)

    def test_a_chosen_time(self):
        # At noon, because there aren't four left late in the evening.
        noon = timezone.localtime().replace(hour=12, minute=0)
        with patch("django.utils.timezone.now", return_value=noon):
            at = self.station.pickup_times()[3]
            self.pick_up(at=at.isoformat())
        order = self.newest()
        self.assertEqual(order.pickup_at, at)
        self.assertEqual(order.start_by, at - timedelta(minutes=15))

    def test_what_the_form_refuses(self):
        count = Order.objects.count()
        for wrong in [
            {"name": ""},
            {"phone": "call me"},
            {"phone": "9" * 60},
            {"at": "9999-12-31T12:00:00+00:00"},
            {"at": "2020-01-01T12:00:00+00:00"},
            {"leave_empty": "x"},
        ]:
            with self.subTest(wrong=wrong):
                self.assertEqual(self.pick_up(**wrong).status_code, 422)
        self.assertEqual(Order.objects.count(), count)

    def test_only_three_at_once(self):
        count = Order.objects.count()
        for _ in range(5):
            page = self.pick_up()
        self.assertContains(page, "still cooking your earlier orders", status_code=422)
        self.assertEqual(Order.objects.count(), count + 3)

    def test_not_when_it_is_turned_off_or_closed(self):
        self.add(self.station, "Coffee")
        Branch.objects.filter(pk=self.station.pk).update(takes_pickup=False)
        count = Order.objects.count()
        self.send(self.station, name="Gita", phone="070 123 456")
        self.assertEqual(Order.objects.count(), count)
        self.station.hours.all().delete()
        Branch.objects.filter(pk=self.station.pk).update(takes_pickup=True)
        self.send(self.station, name="Gita", phone="070 123 456")
        self.assertEqual(Order.objects.count(), count)
        self.assertContains(self.client.get(self.station.get_absolute_url()), "We’re closed now")

    def test_opening_hours(self):
        def at(text):
            return timezone.make_aware(datetime.fromisoformat(text))

        for moment, is_open in [
            ("2026-12-28T10:59", False),  # A Monday, 11 to 23.
            ("2026-12-28T11:00", True),
            ("2026-12-28T22:59", True),
            ("2026-12-28T23:00", False),
            ("2027-01-02T00:59", True),  # After Friday, which goes on until one.
            ("2027-01-02T01:00", False),
            ("2027-01-04T00:30", False),  # After Sunday, which doesn't.
            ("2027-03-27T23:30", True),
        ]:
            with self.subTest(moment=moment):
                self.assertEqual(self.mill.takes_pickup_now(at(moment)), is_open)
        times = self.mill.pickup_times(at("2026-12-28T22:00"))
        self.assertEqual([f"{t:%H:%M}" for t in times], ["22:30", "22:45", "23:00"])
        self.assertEqual(self.mill.pickup_times(at("2026-12-28T22:50")), [])
        # Day and night has no gap, also when the clocks change.
        for hour in range(48):
            moment = at("2027-03-27T12:00") + timedelta(hours=hour)
            self.assertTrue(self.station.takes_pickup_now(moment))


class StaffTests(DiningChecks, TestCase):
    def test_a_button_pressed_twice_counts_once(self):
        order = Order.objects.get(branch=self.mill, status="new")
        self.log_in("mill-cook")
        self.do("start", order)
        self.assertContains(self.do("start", order), "is cooking already")
        self.do("ready", order)
        self.assertContains(self.do("start", order), "is ready already")
        order.refresh_from_db()
        self.assertEqual(order.status, "ready")

    def test_each_role_does_its_own_work(self):
        order = Order.objects.get(branch=self.mill, status="new")
        self.log_in("mill-waiter")
        self.assertEqual(self.client.get(reverse("kitchen", args=["old-mill"])).status_code, 403)
        self.do("start", order, back="floor")
        self.do("sell_out", self.item("Coffee"), back="floor")
        order.refresh_from_db()
        self.assertEqual(order.status, "new")
        self.assertFalse(self.item("Coffee").is_sold_out)
        self.log_in("mill-cook")
        self.assertEqual(self.client.get(reverse("floor", args=["old-mill"])).status_code, 403)
        self.do("open", self.closed)
        self.assertIsNone(service.open_sitting(self.closed))

    def test_sold_out_from_the_kitchen_shows_at_once(self):
        guest = Client(HTTP_HOST=HOST)
        address = self.table.get_absolute_url()
        before = guest.get(address, headers={"X-Live": "1"})
        self.assertEqual(before["X-Live"], "1")
        self.assertEqual(
            guest.get(address, headers={"X-Live": "1"}).content, before.content, "a quiet page"
        )
        self.log_in("mill-cook")
        self.do("sell_out", self.item("Coffee"))
        self.assertNotEqual(guest.get(address, headers={"X-Live": "1"}).content, before.content)
        item = self.item("Coffee")
        self.assertRegex(
            guest.get(address).content.decode(), rf'id="dish-{item.pk}" class="is-out"'
        )
        # Only here.
        self.assertFalse(self.item("Coffee", self.station).is_sold_out)

    def test_nothing_of_another_restaurant(self):
        """Whatever address they type, and whichever number they post."""
        order = Order.objects.get(branch=self.station, status="new")
        table = self.station.tables.get(name="1")
        item = self.item("Coffee", self.station)
        for name in ["mill-manager", "mill-waiter", "mill-cook"]:
            self.log_in(name)
            for page in ["kitchen", "floor", "cards", "do"]:
                address = reverse(page, args=["station"])
                with self.subTest(name=name, page=page):
                    send = self.client.post if page == "do" else self.client.get
                    self.assertEqual(send(address).status_code, 404)
            for step, obj in [("start", order), ("close", table), ("sell_out", item)]:
                with self.subTest(name=name, step=step):
                    self.assertEqual(self.do(step, obj, self.station).status_code, 404)
                    self.assertEqual(self.do(step, obj, self.mill).status_code, 404)
            for obj in [order, order.sitting, table, item, self.station]:
                opts = obj._meta
                page = f"admin:{opts.app_label}_{opts.model_name}"
                with self.subTest(name=name, obj=obj):
                    one = self.client.get(reverse(f"{page}_change", args=[obj.pk]))
                    self.assertIn(one.status_code, (302, 403))
                    many = self.client.get(reverse(f"{page}_changelist"))
                    if many.status_code == 200:
                        found = re.sub(r"<head.*?</head>", "", many.content.decode(), flags=re.S)
                        self.assertNotIn("Station", found)
            self.assertNotContains(self.client.get("/data/"), "Station")

    def test_a_manager_cannot_post_what_is_not_offered(self):
        self.log_in("mill-manager")
        address = reverse("admin:dining_branch_change", args=[self.mill.pk])
        self.client.post(
            address,
            {
                "name": "Mine",
                "is_listed": "",
                "staff": [User.objects.get(username="writer").pk],
                "pickup_minutes": "40",
                "takes_pickup": "on",
                "hours-TOTAL_FORMS": "0",
                "hours-INITIAL_FORMS": "0",
                "tables-TOTAL_FORMS": "0",
                "tables-INITIAL_FORMS": "0",
            },
        )
        self.mill.refresh_from_db()
        self.assertEqual((self.mill.name, self.mill.is_listed), ("Old Mill", True))
        self.assertEqual(self.mill.pickup_minutes, 40)
        self.assertEqual(self.mill.staff.count(), 3)
        dish = Dish.objects.get(name="Pork neck")
        self.client.post(
            reverse("admin:dining_menuitem_add"), {"branch": self.station.pk, "dish": dish.pk}
        )
        self.assertFalse(MenuItem.objects.filter(branch=self.station, dish=dish).exists())
        self.client.post(
            reverse("admin:dining_table_add"),
            {"branch": self.station.pk, "name": "99", "seats": "2"},
        )
        self.assertFalse(Table.objects.filter(name="99").exists())
        self.client.post(
            reverse("admin:dining_table_add"),
            {"branch": self.mill.pk, "name": "99", "seats": "2"},
        )
        self.assertTrue(Table.objects.filter(name="99").exists())

    def test_the_office_sees_all(self):
        self.log_in("office")
        self.assertContains(self.client.get("/data/dining/order/"), "Station")
        self.assertEqual(self.client.get(reverse("kitchen", args=["station"])).status_code, 200)

    def test_cancelling_in_backroom(self):
        order = Order.objects.get(branch=self.mill, status="cooking")
        before = service.bill(order.sitting)
        self.log_in("mill-manager")
        self.press(order, "Cancel")
        self.assertEqual(order.status, "cancelled")
        self.assertLess(service.bill(order.sitting), before)
        self.assertNotIn("Cancel", self.buttons(order))

    def test_strangers_and_writers_stay_out(self):
        for name in [None, "writer"]:
            if name:
                self.log_in(name)
            for page in ["kitchen", "floor", "cards"]:
                response = self.client.get(reverse(page, args=["old-mill"]))
                self.assertEqual(response.status_code, 404 if name else 302)

    def test_queries_do_not_grow_with_orders(self):
        self.log_in("mill-manager")
        pages = [
            reverse("kitchen", args=["old-mill"]),
            reverse("floor", args=["old-mill"]),
            self.table.get_absolute_url(),
        ]

        def count():
            found = []
            for page in pages:
                for headers in [{}, {"X-Live": "1"}]:
                    with CaptureQueriesContext(connection) as queries:
                        self.client.get(page, headers=headers)
                    found.append(len(queries))
            return found

        self.add(self.table, "Coffee")
        self.send(self.table)
        count()  # Fills the cache of content types.
        before = count()
        waiter = User.objects.get(username="mill-waiter")
        for name in ("5", "6", "7"):
            table = self.mill.tables.get(name=name)
            service.open_table(table, waiter)
            for place in (table, self.table):
                self.add(place, "Coffee")
                self.send(place)
        self.assertEqual(count(), before)


class ManyTests(DiningChecks, TestCase):
    """A chain with a dozen restaurants."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_dining", restaurants=12, stdout=StringIO())
        call_command("seed_website", stdout=StringIO())

    def test_guests_find_each_one(self):
        page = self.client.get("/")
        self.assertContains(page, "All 12 restaurants")
        page = self.client.get(reverse("restaurants"))
        for branch in Branch.objects.public():
            self.assertContains(page, f'href="{branch.get_absolute_url()}"')
            self.assertEqual(self.client.get(branch.get_absolute_url()).status_code, 200)
        self.assertNotContains(page, "Harbour")
        page = self.client.get(reverse("restaurants"), {"q": "airport road"})
        self.assertEqual([b.name for b in page.context["records"]], ["Airport"])
        self.assertContains(self.client.get(reverse("restaurants"), {"q": "harbour"}), "Show all")

    def test_head_office_sees_each_one(self):
        self.log_in("office")
        home = self.client.get("/data/")
        choices = self.client.get(reverse("service"))
        cards = self.client.get(reverse("choose_cards"))
        self.assertContains(cards, "Harbour")
        self.assertEqual(Branch.objects.public().count(), 12)
        for branch in Branch.objects.public():
            for name in ["kitchen", "floor"]:
                address = reverse(name, args=[branch.slug])
                self.assertContains(home, address)
                self.assertContains(choices, address)
                self.assertEqual(self.client.get(address).status_code, 200)
            self.assertContains(cards, reverse("cards", args=[branch.slug]))

    def test_somebody_who_works_in_two(self):
        manager = User.objects.get(username="mill-manager")
        manager.branches.add(Branch.objects.get(slug="airport"))
        self.log_in("mill-manager")
        page = self.client.get("/data/")
        for name, is_theirs in [("Old Mill", True), ("Airport", True), ("Station", False)]:
            self.assertEqual(name in page.content.decode(), is_theirs, name)
        self.assertEqual(self.client.get(reverse("kitchen", args=["airport"])).status_code, 200)
        self.assertEqual(self.client.get(reverse("kitchen", args=["bridge"])).status_code, 404)

    def test_queries_do_not_grow_with_restaurants(self):
        self.log_in("office")
        pages = ["/", reverse("restaurants"), "/data/", reverse("service")]

        def count():
            found = []
            for page in pages:
                with CaptureQueriesContext(connection) as queries:
                    self.client.get(page)
                found.append(len(queries))
            return found

        count()
        before = count()
        Branch.objects.bulk_create(
            Branch(name=f"New {n}", slug=f"new-{n}", address="Here") for n in range(20)
        )
        self.assertEqual(count(), before)

    def test_opening_a_new_one(self):
        """All of it in Backroom, by head office."""
        self.log_in("office")
        data = {
            "name": "Pier",
            "slug": "pier",
            "address": "Pier 1",
            "is_listed": "on",
            "takes_pickup": "on",
            "pickup_minutes": "20",
            "staff": [User.objects.get(username="mill-waiter").pk],
            "hours-TOTAL_FORMS": "1",
            "hours-INITIAL_FORMS": "0",
            "hours-0-weekday": "0",
            "hours-0-opens": "10:00",
            "hours-0-closes": "22:00",
            "tables-TOTAL_FORMS": "2",
            "tables-INITIAL_FORMS": "0",
            "tables-0-name": "1",
            "tables-0-seats": "4",
            "tables-1-name": "2",
            "tables-1-seats": "4",
        }
        self.client.post(reverse("admin:dining_branch_add"), data)
        pier = Branch.objects.get(slug="pier")
        self.assertEqual(len({table.code for table in pier.tables.all()}), 2)
        self.press(pier, "Add all missing dishes")
        self.assertEqual(pier.menu.count(), Dish.objects.filter(is_listed=True).count())
        self.assertNotIn("Add all missing dishes", self.buttons(pier))
        table = pier.tables.get(name="1")
        service.open_table(table, User.objects.get(username="mill-waiter"))
        self.add(table, "Coffee")
        self.send(table)
        self.assertEqual(self.newest().branch, pier)
        self.assertEqual(self.newest().number, 1)


class NumbersTests(DiningChecks, TestCase):
    def test_numbers_start_again_every_day(self):
        self.add(self.table, "Coffee")
        self.send(self.table)
        self.assertEqual(self.newest().number, 4)
        tomorrow = timezone.now() + timedelta(days=1)
        self.add(self.table, "Coffee")
        with patch("dining.service.timezone.now", return_value=tomorrow):
            order = service.place_order(
                self.mill,
                self.client.session["guest"],
                self.table.code,
                sitting=service.open_sitting(self.table),
            )
        self.assertEqual(order.number, 1)


@skipUnlessDBFeature("has_select_for_update")
class AtOnceTests(DiningChecks, TransactionTestCase):
    """People who really press at the same moment. Needs PostgreSQL, see the README."""

    # These tests empty the database, and that takes away the page that Wagtail starts with.
    seeds = SEEDS[:1]

    def setUp(self):
        self.setUpTestData()
        super().setUp()

    def together(self, *jobs):
        """Runs them at once. Returns what they gave back, or the problem they had."""
        start, results = Barrier(len(jobs)), [None] * len(jobs)

        def run(place, job):
            try:
                start.wait()
                results[place] = job()
            except service.Problem as problem:
                results[place] = problem
            finally:
                connection.close()

        threads = [Thread(target=run, args=pair) for pair in enumerate(jobs)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        return results

    def fill(self, owner, table, name="Coffee"):
        BasketLine.objects.create(owner=owner, place=table.code, item=self.item(name), quantity=1)

    def order(self, owner, table):
        sitting = service.open_sitting(table)
        return lambda: service.place_order(self.mill, owner, table.code, sitting=sitting)

    def test_numbers(self):
        tables = [self.table, self.mill.tables.get(name="2")] * 4
        for n, table in enumerate(tables):
            self.fill(f"guest{n}", table)
        orders = self.together(*(self.order(f"guest{n}", t) for n, t in enumerate(tables)))
        self.assertEqual(sorted(order.number for order in orders), list(range(4, 12)))

    def test_one_basket_sent_twice(self):
        self.fill("ana", self.table)
        count = Order.objects.count()
        self.together(*[self.order("ana", self.table)] * 4)
        self.assertEqual(Order.objects.count(), count + 1)

    def test_quick_taps(self):
        item = self.item("Coffee")
        tap = lambda: service.change_basket("ana", self.table.code, item, 1)  # noqa: E731
        self.together(*[tap] * 8)
        self.assertEqual(BasketLine.objects.get(owner="ana").quantity, 8)

    def test_an_order_while_the_table_closes(self):
        waiter = User.objects.get(username="mill-waiter")
        garden = self.mill.tables.get(name="Garden 1")
        for n in range(6):
            with self.subTest(n=n):
                sitting = service.open_sitting(garden) or service.open_table(garden, waiter)
                self.fill(f"guest{n}", garden)
                order = self.order(f"guest{n}", garden)
                self.together(order, lambda: service.close_table(garden, waiter))
                sitting.refresh_from_db()
                left = sitting.orders.filter(status="new")
                self.assertFalse(sitting.closed and left.exists(), "closed with an order")
                left.update(status="done")

    def test_one_table_opened_and_one_order_started_by_four(self):
        waiter = User.objects.get(username="mill-manager")
        self.together(*[lambda: service.open_table(self.closed, waiter)] * 4)
        self.assertEqual(Sitting.objects.filter(table=self.closed, closed=None).count(), 1)
        order = Order.objects.get(branch=self.mill, status="new")
        results = self.together(*[lambda: service.move_order(order, "cooking", waiter)] * 4)
        self.assertEqual(sum(result is None for result in results), 1)

    def test_calls(self):
        self.together(*[lambda: service.call(self.table, "bill")] * 6)
        self.assertEqual(Call.objects.filter(sitting__table=self.table).count(), 1)
