"""
A customer and somebody else at the same time, each in a browser of their own. Without Playwright and a
browser these are skipped. CHROMIUM and E2E_BROWSER are as in the restaurant's.
"""

import os
from datetime import timedelta
from unittest import skipUnless

from django.contrib.auth.models import Group, User
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import tag
from django.utils import timezone
from wagtail.models import Locale, Page

from frontroom.browsers import close_after, launch_browser
from frontroom.testing import SiteChecks
from salon import access
from salon import booking as actions
from salon.models import Booking, PrivateLink
from salon.times import last_day, offered

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None


@skipUnless(sync_playwright, "needs Playwright")
class BrowserTests(SiteChecks, StaticLiveServerTestCase):
    seeds = ["seed_salon", "seed_website"]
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
        if not Page.objects.exists():
            # Each of these tests empties the database, also of what Wagtail's migrations put there.
            Locale.objects.get_or_create(language_code="en-gb")
            Page.add_root(title="Root", slug="root")
            Group.objects.get_or_create(name="Editors")
        self.setUpTestData()
        super().setUp()
        self.errors = []
        self.nora = User.objects.get(username="nora")
        self.mine = self.nora.bookings.order_by("starts").first()

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def open(self, address="/your-visits/", name=None, size=(1100, 900), **more):
        context = self.browser.new_context(
            viewport={"width": size[0], "height": size[1]}, timezone_id="Europe/Lisbon", **more
        )
        close_after(self, context)
        page = context.new_page()
        page.set_default_timeout(10_000)
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        if name:
            page.goto(f"{self.live_server_url}/cms/login/?next={address}")
            page.fill("[name=username]", name)
            page.fill("[name=password]", "example")
            page.click("button[type=submit]")
            page.wait_for_url(f"{self.live_server_url}{address}*")
        else:
            page.goto(self.live_server_url + address)
        return page

    def with_link(self, booking, **more):
        _, secret = PrivateLink.make(booking)
        page = self.open(f"/appointment/link/{secret}/", **more)
        self.assertNotIn(secret, page.url)
        return page

    def free(self):
        days = offered(self.mine.service, [self.mine.stylist], timezone.localdate(), last_day())
        return [time for times in days.values() for time in times]

    def words(self, time):
        time = timezone.localtime(time)
        return f"{time:%A} {time.day} {time:%B, %H:%M}"

    @tag("browsers")
    def test_two_people_and_one_time(self):
        """The whole journey: a time that somebody else gets first, another one, and cancelling."""
        old = self.mine.starts
        nora = self.with_link(self.mine)
        nora.evaluate("window.isTheSame = true")
        box = nora.get_by_label("New time")
        wanted = box.locator("option").nth(3).get_attribute("value")
        box.select_option(wanted)
        nora.get_by_label("Anything we should know?").fill("I’m bringing my dog")

        start = next(t for t in self.free() if timezone.localtime(t).isoformat() == wanted)
        time = timezone.localtime(start).strftime("%Y-%m-%dT%H:%M")
        service, stylist = self.mine.service.slug, self.mine.stylist.slug
        other = self.open(f"/book/{service}/?time={time}&stylist={stylist}#details")
        other.get_by_label("Name").fill("Somebody Else")
        other.get_by_label("Email").fill("else@example.com")
        other.get_by_role("button", name="Book this time").click()
        expect(other.locator("h1")).to_have_text(self.words(start))

        nora.get_by_role("button", name="Move it here").click()
        expect(nora.locator(".errorlist")).to_contain_text("That time is taken now")
        expect(nora.get_by_label("Anything we should know?")).to_have_value("I’m bringing my dog")
        expect(nora.get_by_label("New time")).to_have_attribute("aria-invalid", "true")
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.starts, old)

        nora.get_by_label("New time").select_option(index=2)
        nora.get_by_role("button", name="Move it here").click()
        expect(nora.get_by_text("Done. This is how it is now.")).to_be_visible()
        self.mine.refresh_from_db()
        self.assertNotEqual(self.mine.starts, old)
        expect(nora.locator(".appointment-when")).to_have_text(self.words(self.mine.starts))

        nora.get_by_text("Cancel it", exact=True).click()
        nora.get_by_role("button", name="Yes, cancel it").click()
        expect(nora.locator(".appointment-when")).to_have_text("Cancelled")
        expect(nora.get_by_role("button", name="Move it here")).to_have_count(0)
        expect(nora.locator(".events")).to_contain_text("Moved to")

    @tag("browsers")
    def test_the_salon_changes_it_while_somebody_types(self):
        """The status changes by itself, and what they typed stays. Then the old decision is refused."""
        nora = self.open(name="nora")
        nora.evaluate("window.isTheSame = true")
        nora.get_by_label("New time").select_option(index=1)
        wish = nora.get_by_label("Anything we should know?")
        wish.press_sequentially("Half a sen")
        start = self.free()[-1]
        desk = self.open(f"/data/salon/booking/{self.mine.pk}/change/", name="desk")
        local = timezone.localtime(start)
        desk.locator("[name=starts_0]").fill(local.date().isoformat())
        desk.locator("[name=starts_1]").fill(f"{local:%H:%M}")
        desk.locator("[name=starts_1]").press("Tab")
        desk.get_by_role("button", name="Save", exact=True).click()
        expect(nora.locator(".appointment-when")).to_have_text(self.words(start), timeout=15_000)
        self.assertTrue(nora.evaluate("window.isTheSame"))
        expect(wish).to_have_value("Half a sen")
        expect(wish).to_be_focused()
        wish.press_sequentially("tence")
        nora.get_by_role("button", name="Move it here").click()
        expect(nora.get_by_role("alert").first).to_contain_text("has changed since")
        expect(nora.get_by_label("Anything we should know?")).to_have_value("Half a sentence")
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.starts, start)

    def test_a_link_is_stopped_while_the_page_is_open(self):
        page = self.with_link(self.mine)
        expect(page.locator(".facts")).to_contain_text(self.mine.stylist.name)
        access.stop_links(self.mine)
        expect(page.locator(".facts")).to_have_count(0, timeout=15_000)
        expect(page.locator(".live-note")).to_contain_text("isn’t shown any more")

    def test_with_the_keyboard_on_a_small_screen(self):
        page = self.with_link(self.mine, size=(320, 700))
        width = page.evaluate("document.documentElement.scrollWidth")
        self.assertLessEqual(width, 320)
        for _ in range(40):
            page.keyboard.press("Tab")
            if page.evaluate("document.activeElement.name") == "start":
                break
        style = "getComputedStyle(document.activeElement).outlineStyle"
        self.assertEqual(page.evaluate(style), "solid")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Tab")
        page.keyboard.type("From the keyboard")
        page.keyboard.press("Tab")
        self.assertEqual(page.evaluate("document.activeElement.textContent"), "Move it here")
        self.assertEqual(page.evaluate(style), "solid")
        page.keyboard.press("Enter")
        expect(page.get_by_text("Done. This is how it is now.")).to_be_visible()
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.wish, "From the keyboard")

    def test_without_javascript(self):
        page = self.with_link(self.mine, java_script_enabled=False)
        day = timezone.localdate() + timedelta(days=20)
        page.get_by_label("Show times from").fill(day.isoformat())
        page.get_by_role("button", name="Show", exact=True).click()
        page.get_by_label("New time").select_option(index=1)
        page.get_by_role("button", name="Move it here").click()
        expect(page.get_by_text("Done. This is how it is now.")).to_be_visible()
        self.mine.refresh_from_db()
        self.assertGreaterEqual(timezone.localdate(self.mine.starts), day)
        page.get_by_text("Cancel it", exact=True).click()
        page.get_by_role("button", name="Yes, cancel it").click()
        expect(page.locator(".appointment-when")).to_have_text("Cancelled")
        self.assertEqual(Booking.objects.get(pk=self.mine.pk).status, "cancelled")

    def test_the_salon_cancels(self):
        page = self.open(name="nora")
        actions.cancel(self.mine)
        expect(page.locator(".appointment-when")).to_have_text("Cancelled", timeout=15_000)
        page.get_by_text("Cancel it", exact=True).click()
        page.get_by_role("button", name="Yes, cancel it").click()
        expect(page.get_by_role("alert").first).to_contain_text("cancelled already")
