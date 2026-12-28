"""
What only a browser can say, on a host with markup and styles of its own: ``layouts``. The clock of each page stands still, and a test
moves it on. ``python tests/browser.py`` runs it, in all three browsers.
"""

import os

from django.contrib.auth.models import Group
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core.cache import cache
from django.test import tag
from playwright.sync_api import expect, sync_playwright
from wagtail.models import Locale, Page

from frontroom.browsers import close_after, connect_again, cut_off, launch_browser
from talks.models import Booking, Talk

from . import world
from .write import write


class InBrowser(StaticLiveServerTestCase):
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
        if not Page.objects.exists():  # The test before this one cleared what the migrations made.
            Locale.objects.get_or_create(language_code="en")
            Page.add_root(title="Root", slug="root")
        for name in ["Moderators", "Editors"]:
            Group.objects.get_or_create(name=name)
        world.seed()
        cache.clear()
        write()
        self.top, self.inside = (p.id for p in world.home().get_data_blocks())
        self.ants = Talk.objects.get(title="Ants")
        self.errors = []

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def open(self, address="/", width=900):
        context = self.browser.new_context(viewport={"width": width, "height": 700})
        close_after(self, context)
        page = context.new_page()
        page.set_default_timeout(10_000)
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.clock.install(time=1_800_000_000)
        page.clock.pause_at(1_800_000_001)
        page.goto(self.live_server_url + address)
        return page

    def form(self, page, block):
        return page.locator(f'[id="block-{block}-form"]')

    def card(self, page, title="Ants"):
        cards = page.locator(f'[id="seats-{self.inside}"] .card')
        return cards.filter(has_text=title).first

    def fill_in(self, form, name, talk="Ants"):
        form.locator("[name=talk]").select_option(label=talk)
        form.locator("[name=email]").fill("someone@example.com")
        form.locator("[name=name]").fill(name)

    @tag("browsers")
    def test_the_last_seat_goes_while_somebody_types(self):
        page, other = self.open(), self.open()
        form = self.form(page, self.inside)
        self.fill_in(form, "Mira Example")
        box = form.locator("[name=name]")
        box.evaluate("(box) => { window.box = box; box.setSelectionRange(2, 5); }")
        expect(self.card(page)).to_contain_text("1 left")

        theirs = self.form(other, self.top)
        self.fill_in(theirs, "Quicker")
        theirs.locator("button").click()
        expect(other.get_by_text("See you there.")).to_be_visible()

        page.clock.run_for(21_000)
        expect(self.card(page)).to_contain_text("Full. Please choose another one.")
        kept = "() => [box.isConnected && document.activeElement === box, box.value, box.selectionStart]"
        self.assertEqual(page.evaluate(kept), [True, "Mira Example", 2])
        self.assertEqual(form.locator("[name=talk]").input_value(), str(self.ants.pk))

        # The number is news. The service has the last word, also for somebody who didn't look.
        form.locator("button").click()
        form = self.form(page, self.inside)
        expect(form.get_by_text("This talk is full.")).to_be_visible()
        expect(form.locator("[name=name]")).to_have_value("Mira Example")
        self.assertEqual(self.ants.bookings.count(), 1)
        form.locator("[name=talk]").select_option(label="Crows")
        form.locator("button").click()
        expect(page.get_by_text("See you there.")).to_be_visible()
        self.assertEqual(Booking.objects.get(name="Mira Example").talk.title, "Crows")

    @tag("browsers")
    def test_no_answer_and_an_answer_again(self):
        page = self.open()
        box = self.form(page, self.inside).locator("[name=name]")
        box.fill("Mira")
        cut_off(page)
        page.clock.run_for(21_000)
        note = page.locator(f'[id="seats-{self.inside}"] + .live-note')
        expect(note).to_contain_text("may be out of date")
        expect(self.card(page)).to_contain_text("1 left")  # The last one that was seen.
        Booking.objects.create(talk=self.ants, name="Quicker", email="q@example.com")
        connect_again(page)
        page.clock.run_for(21_000)
        expect(self.card(page)).to_contain_text("Full.")
        expect(note).not_to_contain_text("may be out of date")
        expect(box).to_have_value("Mira")
        expect(box).to_be_focused()

    @tag("browsers")
    def test_the_look_of_the_host_on_a_phone_and_a_desk(self):
        for width in [320, 1280]:
            with self.subTest(width=width):
                page = self.open(width=width)
                self.look_at_page(page, width)
                form = self.form(page, self.inside)
                self.fill_in(form, "Mira")
                form.locator("[name=email]").fill("nonsense@x")
                form.locator("[name=email]").press("Enter")
                error = self.form(page, self.inside).locator(".errorlist")
                expect(error).to_be_visible()
                expect(error).to_have_css("color", "rgb(170, 0, 0)")  # From school.css.
                expect(self.form(page, self.top).locator(".errorlist")).to_have_count(0)
                self.look_at_page(page, width)

    def look_at_page(self, page, width):
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
        columns = page.locator(".columns > div")
        first, second = (columns.nth(n).bounding_box() for n in [0, 1])
        self.assertEqual(second["y"] > first["y"], width == 320)  # Below, or beside it.
        for trap in page.locator(".field-leave_empty").all():
            box = trap.bounding_box()
            self.assertLess(box["x"] + box["width"], 0)

    def test_with_the_keyboard_only(self):
        page = self.open()
        found = []
        for _ in range(60):
            page.keyboard.press("Tab")
            now = page.evaluate(
                """() => {
                  const it = document.activeElement;
                  const style = getComputedStyle(it);
                  const form = it.closest("form")?.id ?? "";
                  return [form, it.name || it.textContent.trim(), style.outlineStyle, style.outlineWidth];
                }"""
            )
            found.append(now)
            if now[0] == f"block-{self.inside}-form" and now[1] == "Book":
                break
        mine = [name for form, name, *_ in found if form == f"block-{self.inside}-form"]
        self.assertEqual(mine, ["talk", "name", "email", "Book"])  # Not the field for programs.
        self.assertEqual({tuple(one[2:]) for one in found}, {("solid", "3px")})
        page.keyboard.press("Shift+Tab")
        page.keyboard.type("kim@example.com")
        page.keyboard.press("Shift+Tab")
        page.keyboard.type("Kim")
        page.keyboard.press("Shift+Tab")
        page.keyboard.type("Crows")
        page.keyboard.press("Tab")
        page.keyboard.press("Enter")
        expect(page.get_by_text("See you there.")).to_be_visible()
        self.assertEqual(Booking.objects.get(name="Kim").talk.title, "Crows")
