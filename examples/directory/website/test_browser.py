"""
Two lists on one page, in a browser. Without Playwright and a browser these are skipped. CHROMIUM can be the
path of a browser that's there already, and E2E_BROWSER another one: "firefox" or "webkit".
"""

import os
from unittest import skipUnless

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import tag

from frontroom.browsers import close_after, launch_browser
from frontroom.seeding import make_website
from frontroom.testing import SiteChecks
from places.models import Place

from .models import ContentPage

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None


@skipUnless(sync_playwright, "needs Playwright")
@tag("browsers")
class PagesInABrowserTests(SiteChecks, StaticLiveServerTestCase):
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
        super().setUp()
        for name in ["Kite", "Lamp"]:
            Place.objects.bulk_create(
                Place(
                    name=f"{name} {n:02}", slug=f"{name}-{n}", street="Lane 1", status="published"
                )
                for n in range(60)
            )
        body = [("places", {"heading": name, "show_map": False}) for name in ["First", "Second"]]
        home = make_website("Mends", ContentPage(title="Mends", slug="home", body=body))
        self.ids = [block.id for block in home.body]

    def open(self, **options):
        context = self.browser.new_context(viewport={"width": 900, "height": 700}, **options)
        close_after(self, context)
        page = context.new_page()
        page.set_default_timeout(10_000)
        page.goto(self.live_server_url)
        return page, [page.locator(f'[id="block-{block_id}"]') for block_id in self.ids]

    def expect_page(self, block, first, number):
        expect(block.locator("h3").first).to_have_text(first)
        expect(block.locator("[aria-current=page]")).to_have_text(str(number))

    def test_search_and_turn_pages_in_two_lists(self):
        """With the keyboard for one step, and without any script: these are links and forms."""
        page, (first, second) = self.open(java_script_enabled=False)
        second.get_by_label("Search").fill("lamp")
        second.get_by_role("button", name="Search").click()
        self.expect_page(second, "Lamp 00", 1)
        second.get_by_role("link", name="Page 3", exact=True).click()
        self.expect_page(second, "Lamp 50", 3)

        first.get_by_label("Search").fill("kite")
        first.get_by_label("Search").press("Enter")
        self.expect_page(first, "Kite 00", 1)
        first.get_by_role("link", name="Next").focus()
        page.keyboard.press("Enter")
        self.expect_page(first, "Kite 25", 2)
        self.assertTrue(page.url.endswith(f"#block-{self.ids[0]}"), page.url)
        self.expect_page(second, "Lamp 50", 3)
        first.get_by_role("link", name="Previous").click()
        self.expect_page(first, "Kite 00", 1)
        page.go_back()
        self.expect_page(first, "Kite 25", 2)

        # A new search begins at its first page, and the other list stays where it was.
        first.get_by_label("Search").fill("lamp")
        first.get_by_role("button", name="Search").click()
        self.expect_page(first, "Lamp 00", 1)
        self.expect_page(second, "Lamp 50", 3)
        expect(second.get_by_label("Search")).to_have_value("lamp")
