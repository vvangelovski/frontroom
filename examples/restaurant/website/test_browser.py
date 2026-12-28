"""
A guest's phone and the screens for staff, open at the same time. Without Playwright and a browser
these are skipped. CHROMIUM can be the path of a browser that's there already, and E2E_BROWSER another
one: "firefox" or "webkit". Those with the tag "browsers" run in all three in CI.
"""

import os
import re
from io import StringIO
from unittest import skipUnless

from django.contrib.auth.models import Group
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core.management import call_command
from django.test import tag
from django.urls import reverse
from wagtail.models import Locale, Page

from dining.models import Branch, MenuItem, Order
from frontroom.browsers import close_after, connect_again, cut_off, launch_browser
from frontroom.testing import SiteChecks

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None


@skipUnless(sync_playwright, "needs Playwright")
class BrowserTests(SiteChecks, StaticLiveServerTestCase):
    seeds = ["seed_dining"]
    host = "localhost"

    @classmethod
    def setUpClass(cls):
        os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "1"  # Playwright runs a loop in this thread.
        super().setUpClass()
        cls.play = sync_playwright().start()
        cls.addClassCleanup(cls.play.stop)
        cls.browser = launch_browser(cls.play)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.setUpTestData()
        super().setUp()
        self.errors = []
        self.mill = Branch.objects.get(slug="old-mill")
        self.table = self.mill.tables.get(name="4")

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def open(self, address, name=None, size=(390, 844)):
        context = self.browser.new_context(viewport={"width": size[0], "height": size[1]})
        close_after(self, context)
        page = context.new_page()
        page.set_default_timeout(10_000)
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.goto(self.live_server_url + address)
        if name:
            page.fill("[name=username]", name)
            page.fill("[name=password]", "example")
            page.click("button[type=submit]")
            # The whole address, because the one of the login ends in this one too.
            page.wait_for_url(self.live_server_url + address)
        return page

    @tag("browsers")
    def test_an_order_goes_around(self):
        """Nobody reloads anything."""
        phone = self.open(self.table.get_absolute_url())
        kitchen = self.open(reverse("kitchen", args=["old-mill"]), "mill-cook", (1280, 800))
        floor = self.open(reverse("floor", args=["old-mill"]), "mill-waiter")

        phone.get_by_role("button", name="Add Coffee").click()
        phone.get_by_role("button", name="One more Coffee").click()
        expect(phone.locator(".basket")).to_contain_text("2 things")
        phone.get_by_role("link", name="Check and send").click()
        phone.get_by_label("A remark for the kitchen about Coffee").fill("No sugar")
        # Another one doesn't lose what was typed.
        phone.get_by_role("button", name="One more Coffee").click()
        expect(phone.locator(".count span")).to_have_text("3")
        expect(phone.get_by_label("A remark for the kitchen")).to_have_value("No sugar")
        phone.get_by_role("button", name="Send to the kitchen").click()
        expect(phone.locator("#messages")).to_contain_text("is at the kitchen")

        order = Order.objects.order_by("-pk").first()
        ticket = kitchen.locator(f"#order-{order.pk}")
        expect(ticket).to_contain_text("No sugar")
        ticket.get_by_role("button", name="Start").click()
        mine = phone.locator(".sent li", has_text=f"Order {order.number}")
        expect(mine).to_contain_text("Being cooked")
        ticket.get_by_role("button", name="Ready").click()
        expect(ticket).to_have_count(0)
        expect(mine).to_contain_text("Ready")
        floor.get_by_role("button", name=f"Served order {order.number}", exact=True).click()
        expect(mine).to_contain_text("Served")

    @tag("browsers")
    def test_a_guests_own_orders(self):
        """In a page that editors write, for the phone that ordered and for no other."""
        if not Page.objects.exists():
            # The test before this one emptied the database, also of what Wagtail's migrations put there.
            Locale.objects.get_or_create(language_code="en-gb")
            Page.add_root(title="Root", slug="root")
            Group.objects.get_or_create(name="Editors")
        call_command("seed_website", stdout=StringIO())
        phone = self.open(self.table.get_absolute_url())
        phone.get_by_role("button", name="Add Coffee").click()
        phone.get_by_role("link", name="Check and send").click()
        phone.get_by_role("button", name="Send to the kitchen").click()
        expect(phone.locator("#messages")).to_contain_text("is at the kitchen")
        order = Order.objects.latest("pk")
        phone.goto(f"{self.live_server_url}/how-it-works/")
        mine = phone.locator(".own-order")
        expect(mine).to_contain_text(f"Order {order.number}: In line at the kitchen")
        stranger = self.open("/how-it-works/")
        expect(stranger.locator(".own-order")).to_have_count(0)
        expect(stranger.get_by_text("Nothing in the last day.")).to_be_visible()

        # Nobody reloads.
        link = mine.get_by_role("link", name=f"Order {order.number}")
        phone.evaluate("window.isTheSame = true")
        kitchen = self.open(reverse("kitchen", args=["old-mill"]), "mill-cook", (1280, 800))
        kitchen.locator(f"#order-{order.pk}").get_by_role("button", name="Start").click()
        expect(mine).to_contain_text("Being cooked")
        self.assertTrue(phone.evaluate("window.isTheSame"))
        width = "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
        self.assertTrue(phone.evaluate(width))
        link.focus()
        phone.keyboard.press("Enter")
        expect(phone).to_have_url(self.live_server_url + order.get_absolute_url())
        expect(phone.locator(".lines")).to_contain_text("Coffee")

    @tag("browsers")
    def test_a_guest_presses_twice(self):
        """One order, and the kitchen gets it in the page that it has open."""
        before = Order.objects.count()
        kitchen = self.open(reverse("kitchen", args=["old-mill"]), "mill-cook", (1280, 800))
        kitchen.evaluate("window.isTheSame = true")
        phone = self.open(self.table.get_absolute_url())
        phone.get_by_role("button", name="Add Coffee").click()
        phone.get_by_role("link", name="Check and send").click()
        phone.get_by_role("button", name="Send to the kitchen").dblclick()
        expect(phone.locator("#messages")).to_contain_text("is at the kitchen")
        order = Order.objects.latest("pk")
        expect(kitchen.locator(f"#order-{order.pk}")).to_contain_text("Coffee")
        self.assertTrue(kitchen.evaluate("window.isTheSame"))
        self.assertEqual(Order.objects.count(), before + 1)

    def test_the_two_windows_of_the_readme(self):
        """Its steps, with what's in the database after each part. Change both together."""
        before = Order.objects.count()
        staff = self.open(reverse("floor", args=["old-mill"]), "mill-manager", (1280, 800))
        link = staff.get_by_role("link", name="Order for them at Table 4")
        phone = self.open(link.get_attribute("href"))
        staff.get_by_role("link", name="Kitchen").click()
        phone.get_by_role("button", name="Add Coffee").click()
        phone.get_by_role("link", name="Check and send").click()
        phone.get_by_role("button", name="Send to the kitchen").click()
        expect(phone.locator("#messages")).to_contain_text("is at the kitchen")

        order = Order.objects.latest("pk")
        self.assertEqual(Order.objects.count(), before + 1)
        ticket = staff.locator(f"#order-{order.pk}")
        expect(ticket).to_contain_text("Table 4")
        ticket.get_by_role("button", name="Start").click()
        mine = phone.locator(".sent li", has_text=f"Order {order.number}")
        expect(mine).to_contain_text("Being cooked")
        ticket.get_by_role("button", name="Ready").click()
        expect(mine).to_contain_text("Ready")
        staff.get_by_role("link", name="Tables").click()
        staff.get_by_role("button", name=f"Served order {order.number}", exact=True).click()
        expect(mine).to_contain_text("Served")
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.DONE)

        # The kitchen runs out while the guest looks at what they chose.
        staff.get_by_role("link", name="Kitchen").click()
        phone.get_by_role("button", name="Add Shopska").click()
        phone.get_by_role("button", name="Add Coffee").click()
        expect(phone.locator(".basket")).to_contain_text("2 things")
        phone.get_by_role("link", name="Check and send").click()
        staff.locator(".stock").get_by_role("button", name="Shopska").click()
        expect(staff.locator(".stock").get_by_role("button", name="Shopska")).to_contain_text(
            "Sold out"
        )
        send = phone.get_by_role("button", name="Send to the kitchen")
        send.click()
        expect(phone.locator("#messages")).to_contain_text("Just sold out: Shopska. Take it off")
        self.assertEqual(Order.objects.count(), before + 1)
        phone.get_by_role("button", name="One Shopska less").click()
        expect(phone.locator(".lines li")).to_have_count(1)
        send.click()
        expect(phone.locator("#messages")).to_contain_text("is at the kitchen")
        self.assertEqual(Order.objects.count(), before + 2)
        last = Order.objects.latest("pk")
        self.assertEqual([line.name for line in last.lines.all()], ["Coffee"])

    def test_calling_a_waiter(self):
        phone = self.open(self.table.get_absolute_url())
        floor = self.open(reverse("floor", args=["old-mill"]), "mill-waiter")
        phone.get_by_role("button", name="Call a waiter").click()
        expect(phone.locator(".called")).to_contain_text("on the way")
        floor.get_by_role("button", name="On my way to Table 4").click()
        expect(phone.get_by_role("button", name="Call a waiter")).to_be_visible()

    def test_sold_out_while_somebody_reads(self):
        item = MenuItem.objects.get(branch=self.mill, dish__name="Coffee")
        phone = self.open(self.table.get_absolute_url())
        kitchen = self.open(reverse("kitchen", args=["old-mill"]), "mill-cook")
        phone.get_by_role("button", name="Add Coffee").scroll_into_view_if_needed()
        place = phone.evaluate("scrollY")
        self.assertGreater(place, 500)
        kitchen.get_by_role("button", name="Coffee").click()
        expect(phone.locator(f"#dish-{item.pk}")).to_contain_text("Sold out")
        self.assertLess(abs(phone.evaluate("scrollY") - place), 60, "they lost their place")

    def test_opening_a_table(self):
        table = self.mill.tables.get(name="1")
        phone = self.open(table.get_absolute_url())
        expect(phone.locator(".intro")).to_contain_text("isn’t open yet")
        floor = self.open(reverse("floor", args=["old-mill"]), "mill-waiter")
        floor.get_by_role("button", name="Open Table 1").click()
        expect(phone.get_by_role("button", name="Add Coffee")).to_be_visible()
        floor.get_by_role("button", name="Close Table 1").click()
        expect(phone.get_by_role("button", name="Add Coffee")).to_have_count(0)

    @tag("browsers")
    def test_no_connection(self):
        """The kitchen has to know that nothing new will show, and catch up by itself."""
        kitchen = self.open(reverse("kitchen", args=["old-mill"]), "mill-cook")
        note = kitchen.locator("[data-live-down]")
        cut_off(kitchen)
        expect(note).to_be_visible(timeout=15_000)
        order = Order.objects.get(branch=self.mill, status="new")
        Order.objects.filter(pk=order.pk).update(status="cancelled")
        connect_again(kitchen)
        expect(kitchen.locator(f"#order-{order.pk}")).to_have_count(0)
        expect(note).to_be_hidden()

    def test_sound_for_something_new(self):
        kitchen = self.open(reverse("kitchen", args=["old-mill"]), "mill-cook")
        kitchen.evaluate(
            """() => {
              window.tones = 0;
              const start = OscillatorNode.prototype.start;
              OscillatorNode.prototype.start = function (at) {
                window.tones += 1;
                return start.call(this, at);
              };
            }"""
        )
        kitchen.get_by_role("button", name="Turn sound on").click()
        expect(kitchen.get_by_role("button", name="Sound is on")).to_be_visible()
        tried = kitchen.evaluate("tones")
        phone = self.open(self.table.get_absolute_url())
        phone.get_by_role("button", name="Add Coffee").click()
        phone.get_by_role("link", name="Check and send").click()
        phone.get_by_role("button", name="Send to the kitchen").click()
        expect(phone.locator("#messages")).to_contain_text(re.compile("Order .* kitchen"))
        kitchen.wait_for_function(f"tones === {tried + 2}")
        expect(kitchen.get_by_role("button", name="Sound is on")).to_be_visible()

    def test_the_enter_key_sends_nothing(self):
        phone = self.open(self.table.get_absolute_url())
        phone.get_by_role("button", name="Add Coffee").click()
        phone.get_by_role("link", name="Check and send").click()
        count = Order.objects.count()
        remark = phone.get_by_label("A remark for the kitchen")
        remark.fill("Hot")
        remark.press("Enter")
        phone.wait_for_function("document.querySelector('[id^=remark]')?.defaultValue === 'Hot'")
        self.assertEqual(Order.objects.count(), count)
