"""
Somebody fills in a form while others change the records. Without Playwright and a browser these are
skipped. CHROMIUM can be the path of a browser that's there already, and E2E_BROWSER another one: "firefox"
or "webkit". Those with the tag "browsers" run in all three in CI.

The clock of each page stands still. A test moves it on, so nothing here waits for a timer.
"""

import json
import os
from unittest import skipUnless

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core.cache import cache
from django.test import tag
from wagtail.models import Locale, Page

from courses.models import Course, Enrolment
from courses.services import enrol
from frontroom.browsers import close_after, connect_again, cut_off, launch_browser
from frontroom.seeding import add_page, make_user, make_website

from .models import ContentPage, SchoolPage

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None

TOP, RIGHT = "top-block", "right-block"
LISTEN = """() => {
  window.heard = [];
  new MutationObserver((changes) => {
    for (const change of changes) {
      const target = change.target.parentElement?.closest("[role=status]") ?? change.target;
      if (target.closest?.("[role=status]") && target.textContent) heard.push(target.textContent);
    }
  }).observe(document, { subtree: true, childList: true, characterData: true });
}"""


class BrowserCase(StaticLiveServerTestCase):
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
        cache.clear()  # Of how many forms were sent.
        if not Page.objects.exists():  # The test before this one cleared what the migrations made.
            Locale.objects.get_or_create(language_code="en")
            Page.add_root(title="Root", slug="root")
        for name, school, places in [
            ("Pottery", "north", 10),
            ("Glazing", "north", 10),
            ("Drawing", "south", 1),
            ("Drawing at night", "south", 5),
            ("Etching", "south", 5),
        ]:
            slug = name.lower().replace(" ", "-")
            Course.objects.create(name=name, slug=slug, school=school, places=places)
        self.drawing = Course.objects.get(slug="drawing")
        self.home = make_website("Evening Classes", ContentPage(title="Home"))
        self.publish(self.home, self.two_placements())
        self.errors = []

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def two_placements(self, **layout):
        right = [{"type": "seats", "value": {"school": "south"}, "id": RIGHT}]
        columns = {"left": [], "right": right, "members_only": False, **layout}
        return [
            {"type": "seats", "value": {"school": "north"}, "id": TOP},
            {"type": "columns", "value": columns, "id": "layout"},
        ]

    def publish(self, page, body):
        page.body = body
        page.save_revision().publish()

    def open(self, address="/", client=None, **options):
        context = self.browser.new_context(viewport={"width": 900, "height": 600}, **options)
        close_after(self, context)
        if client:
            cookie = client.cookies["sessionid"].value
            context.add_cookies(
                [{"name": "sessionid", "value": cookie, "url": self.live_server_url}]
            )
        page = context.new_page()
        page.set_default_timeout(10_000)
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.looks, page.answered = [], []
        for event in ["requestfinished", "requestfailed"]:
            page.on(event, lambda request: request in page.looks and page.answered.append(request))
        page.on(
            "request",
            lambda request: request.resource_type == "fetch" and page.looks.append(request),
        )
        if options.get("java_script_enabled", True):
            page.clock.install(time=1_800_000_000)
            page.clock.pause_at(1_800_000_001)
        page.goto(self.live_server_url + address)
        if options.get("java_script_enabled", True):
            page.evaluate(LISTEN)
        return page

    def part(self, page, block_id=RIGHT, name="availability"):
        return page.locator(f'[id="{name}-{block_id}"]')

    def form(self, page, block_id=RIGHT):
        return page.locator(f'[id="block-{block_id}-form"]')

    def replace_parts(self, page, parts):
        """Other parts than those of the site, in every answer: {id: (seconds, content)}."""

        def answer(route):
            html = "".join(
                f'<div id="{i}" data-live="{seconds}">{content}</div>'
                for i, (seconds, content) in parts.items()
            )
            script = (
                f'<script src="{self.live_server_url}/static/frontroom/live.js" defer></script>'
            )
            route.fulfill(content_type="text/html", body=f"<!doctype html>{script}{html}")

        page.route(self.live_server_url + "/", answer)
        page.goto(self.live_server_url + "/")
        page.evaluate(LISTEN)

    def answer(self, page, **answer):
        """The same to every look from now on."""

        def give(route):
            if route.request.resource_type == "fetch":
                route.fulfill(**answer)
            else:
                route.fallback()

        page.route("**/*", give)

    def hold(self, page):
        """Holds each answer to the script, as it was when the server gave it."""
        held = []

        def keep(route):
            if route.request.resource_type != "fetch":
                return route.fallback()
            held.append((route, route.fetch()))

        page.route("**/*", keep)
        return held

    def wait_for(self, page, found):
        """For something here, not on the page."""
        for _ in range(200):
            if found():
                return
            page.wait_for_timeout(25)  # Of this process. The page's own clock stands still.
        self.fail("This never came.")

    def wait_for_looks(self, page, count):
        """Also until the script has dealt with the answers."""
        self.wait_for(page, lambda: len(page.answered) == count)
        page.wait_for_timeout(50)
        self.assertEqual(len(page.looks), count)

    def hide(self, page, is_hidden):
        page.evaluate(
            """(hidden) => {
              Object.defineProperty(document, "hidden", { value: hidden, configurable: true });
              document.dispatchEvent(new Event("visibilitychange"));
            }""",
            is_hidden,
        )


@skipUnless(sync_playwright, "needs Playwright")
class LastSeatTests(BrowserCase):
    def fill_in(self, page):
        """Both searches, the last place, and a name with the caret in the middle of it."""
        page.locator(f'[id="block-{TOP}"] .filters [type=text]').fill("pottery")
        page.locator(f'[id="block-{TOP}"] .filters button').click()
        page.wait_for_url("**pottery**")
        page.locator(f'[id="block-{RIGHT}"] .filters [type=text]').fill("drawing")
        page.locator(f'[id="block-{RIGHT}"] .filters button').click()
        page.wait_for_url("**=drawing**")
        page.evaluate(LISTEN)
        self.form(page, TOP).locator("[name=name]").fill("Somebody else")
        form = self.form(page)
        form.locator("[name=course]").select_option("drawing")
        name = form.locator("[name=name]")
        name.fill("Mira Example")
        name.evaluate("(box) => { window.box = box; box.setSelectionRange(2, 5); }")

    def assert_kept(self, page):
        found = page.evaluate(
            """() => ({
              same: box.isConnected && document.activeElement === box,
              value: box.value,
              caret: [box.selectionStart, box.selectionEnd],
            })"""
        )
        self.assertEqual(found, {"same": True, "value": "Mira Example", "caret": [2, 5]})
        self.assertEqual(self.form(page).locator("[name=course]").input_value(), "drawing")
        other = self.form(page, TOP).locator("[name=name]")
        self.assertEqual(other.input_value(), "Somebody else")
        self.assert_searches_kept(page)

    def assert_searches_kept(self, page):
        for block_id, text, names in [
            (TOP, "pottery", ["Pottery"]),
            (RIGHT, "drawing", ["Drawing", "Drawing at night"]),
        ]:
            search = page.locator(f'[id="block-{block_id}"] .filters [type=text]')
            self.assertEqual(search.input_value(), text)
            expect(self.part(page, block_id, "list").locator("li")).to_have_text(names)

    @tag("browsers")
    def test_the_last_place_goes_while_somebody_types(self):
        for name, address in [("frontroom's base", "/"), ("a base of its own", "/school/")]:
            with self.subTest(name):
                if address != "/":
                    Enrolment.objects.all().delete()
                    page = add_page(self.home, SchoolPage(title="School", slug="school"))
                    self.publish(page, self.two_placements())
                self.check_last_place(address)

    def check_last_place(self, address):
        page = self.open(address)
        self.fill_in(page)
        place = page.evaluate("scrollY")
        self.assertGreater(place, 100)
        top = page.evaluate("box.getBoundingClientRect().top")
        choices = self.part(page).locator("li")
        expect(choices.first).to_have_text("Drawing: 1 left")

        enrol(self.drawing, "Quicker", "q@example.com")
        page.clock.run_for(20_000)
        expect(choices.first).to_have_text("Drawing: full, choose another one")
        self.assert_kept(page)
        expect(self.part(page, TOP).locator("li").first).to_have_text("Glazing: 10 left")
        self.assertLess(abs(page.evaluate("box.getBoundingClientRect().top") - top), 2)

        # Typing goes on where it was. Then the keyboard is enough to choose another one and send.
        page.keyboard.type("n")
        self.assertEqual(page.evaluate("box.value"), "MinExample")
        page.keyboard.press("Shift+Tab")
        page.keyboard.type("Drawing at")
        self.form(page).locator("[name=email]").fill("m@example.com")
        page.keyboard.press("Enter")
        page.wait_for_url("**sent=**")
        expect(page.locator(f'[id="block-{RIGHT}"] .thanks')).to_have_count(1)
        expect(page.locator(".thanks")).to_have_count(1)
        self.assert_searches_kept(page)
        page.reload()
        expect(page.locator(".thanks")).to_have_count(1)
        taken = Enrolment.objects.order_by("pk").values_list("name", "course__slug")
        self.assertEqual(len(taken), 2)
        self.assertEqual(taken[1][1], "drawing-at-night")

    def test_sent_before_the_news_arrives(self):
        """A stale form. The answer to a look is still on its way when it's sent."""
        page = self.open()
        self.fill_in(page)
        held = self.hold(page)
        page.clock.run_for(20_000)
        self.wait_for(page, lambda: held)
        enrol(self.drawing, "Quicker", "q@example.com")
        self.form(page).locator("[name=email]").fill("m@example.com")
        with page.expect_response(lambda r: r.request.method == "POST") as sent:
            self.form(page).locator("button").click()
        self.assertEqual(sent.value.status, 422)
        page.wait_for_load_state()
        expect(self.form(page).locator(".errorlist")).to_have_text("The last place has just gone.")
        expect(self.form(page, TOP).locator(".errorlist")).to_have_count(0)
        self.assertEqual(self.form(page).locator("[name=course]").input_value(), "drawing")
        self.assertEqual(self.form(page).locator("[name=name]").input_value(), "Mira Example")
        self.assertEqual(Enrolment.objects.get().name, "Quicker")
        self.assert_searches_kept(page)

        # The errors and what was typed also survive the next looks.
        page.unroute_all()
        Course.objects.filter(slug="etching").update(places=3)
        page.clock.run_for(20_000)
        expect(self.part(page).locator("li").last).to_have_text("Etching: 3 left")
        expect(self.form(page).locator(".errorlist")).to_have_count(1)
        self.assertEqual(self.form(page).locator("[name=name]").input_value(), "Mira Example")
        self.assert_searches_kept(page)

    @tag("browsers")
    def test_typing_starts_after_the_look(self):
        page = self.open()
        held = self.hold(page)
        enrol(self.drawing, "Quicker", "q@example.com")
        page.clock.run_for(20_000)
        self.wait_for(page, lambda: held)
        name = self.form(page).locator("[name=name]")
        name.press_sequentially("Mira")
        name.evaluate("(box) => { window.box = box; box.setSelectionRange(1, 3); }")
        for route, answer in held:
            route.fulfill(response=answer)
        expect(self.part(page).locator("li").first).to_contain_text("full")
        self.assertEqual(
            page.evaluate("[box === document.activeElement, box.value, box.selectionStart]"),
            [True, "Mira", 1],
        )

    def test_without_javascript(self):
        page = self.open(java_script_enabled=False)
        enrol(self.drawing, "Quicker", "q@example.com")
        form = self.form(page)
        form.locator("[name=course]").select_option("drawing")
        form.locator("[name=name]").fill("Mira")
        form.locator("[name=email]").fill("m@example.com")
        form.locator("button").click()
        expect(form.locator(".errorlist")).to_have_text("The last place has just gone.")
        form.locator("[name=course]").select_option("etching")
        form.locator("button").click()
        expect(page.locator(".thanks")).to_have_count(1)
        self.assertEqual(Enrolment.objects.count(), 2)


@skipUnless(sync_playwright, "needs Playwright")
class LookTests(BrowserCase):
    """When the script looks, and what it does with the answer."""

    def test_one_look_for_all_parts_that_are_due(self):
        page = self.open()
        enrol(self.drawing, "Quicker", "q@example.com")
        page.clock.run_for(20_000)
        expect(self.part(page)).to_contain_text("full")
        self.assertEqual(len(page.looks), 1)

    def test_each_part_keeps_its_own_interval(self):
        parts = {"fast": (5, "0"), "slow": (20, "0"), "none": ("None", "0"), "zero": (0, "0")}
        page = self.open()
        self.replace_parts(page, parts)
        parts |= {name: (parts[name][0], "1") for name in parts}
        for look in [1, 2, 3]:
            parts["fast"] = (5, f"Look {look}")
            page.clock.run_for(5_000)
            expect(page.locator("#fast")).to_have_text(f"Look {look}")
            expect(page.locator("#slow")).to_have_text("0")
        page.clock.run_for(5_000)
        expect(page.locator("#slow")).to_have_text("1")
        self.assertEqual(len(page.looks), 4)
        expect(page.locator("#none")).to_have_text("0")
        expect(page.locator("#zero")).to_have_text("0")

    def test_a_slow_answer(self):
        """One look at a time, no catching up on those that were missed, and an end to waiting."""
        parts = {"fast": (5, "0")}
        page = self.open()
        self.replace_parts(page, parts)
        held = []
        page.route("**/*", lambda route: held.append(route))
        page.clock.run_for(28_000)
        self.wait_for(page, lambda: held)
        self.assertEqual(len(page.looks), 1)
        held.pop().fulfill(content_type="text/html", body='<p id="fast">1</p>')
        expect(page.locator("#fast")).to_have_text("1")
        page.clock.run_for(1_000)
        self.assertEqual(len(page.looks), 1)
        page.clock.run_for(1_000)
        self.wait_for(page, lambda: len(page.looks) == 2)
        page.clock.run_for(31_000)
        expect(page.locator("#fast + .live-note")).to_contain_text("may be out of date")

    @tag("browsers")
    def test_the_connection_goes_and_comes_back(self):
        page = self.open()
        self.form(page).locator("[name=name]").fill("Mira")
        cut_off(page)
        note = page.locator(f'[id="availability-{RIGHT}"] + .live-note')
        page.clock.run_for(20_000)
        expect(note).to_contain_text("may be out of date")
        expect(self.part(page)).to_contain_text("Drawing: 1 left")
        page.clock.run_for(20_000)
        self.wait_for_looks(page, 2)
        connect_again(page)
        page.clock.run_for(20_000)
        expect(note).to_be_hidden()
        page.clock.run_for(20_000)
        self.wait_for_looks(page, 4)
        enrol(self.drawing, "Quicker", "q@example.com")
        page.clock.run_for(20_000)
        expect(self.part(page)).to_contain_text("full")
        heard = page.evaluate("heard")
        self.assertEqual(len(heard), 3, heard)
        self.assertIn("may be out of date", heard[0])
        self.assertIn("up to date again", heard[1])
        self.assertIn("Changed", heard[2])

    @tag("browsers")
    def test_answers_that_are_no_good(self):
        """An error, another kind of file, or an id that's there twice change nothing."""
        page = self.open()
        note = page.locator(f'[id="availability-{RIGHT}"] + .live-note')
        twice = f'<p id="availability-{RIGHT}">One</p><p id="availability-{RIGHT}">Two</p>'
        for bad in [
            {"status": 500, "content_type": "text/html", "body": twice},
            {"status": 200, "content_type": "application/json", "body": twice},
            {"status": 200, "content_type": "text/html", "body": twice},
        ]:
            with self.subTest(bad=bad):
                looks = len(page.looks)
                self.answer(page, **bad)
                page.clock.run_for(20_000)
                expect(note).to_contain_text("may be out of date")
                self.assertEqual(len(page.looks), looks + 1)
                expect(self.part(page)).to_contain_text("Drawing: 1 left")
                page.unroute_all()
                page.clock.run_for(20_000)
                expect(note).to_be_hidden()

    def test_hidden_and_back(self):
        page = self.open()
        self.hide(page, True)
        page.clock.run_for(100_000)
        self.assertEqual(len(page.looks), 0)
        enrol(self.drawing, "Quicker", "q@example.com")
        self.hide(page, False)
        expect(self.part(page)).to_contain_text("full")
        self.assertEqual(len(page.looks), 1)
        page.clock.run_for(19_000)
        self.assertEqual(len(page.looks), 1)
        Course.objects.filter(slug="etching").update(places=3)
        page.clock.run_for(1_000)
        expect(self.part(page)).to_contain_text("Etching: 3 left")
        self.assertEqual(len(page.looks), 2)

    def test_a_block_that_moves_or_goes(self):
        page = self.open()
        top = self.part(page, TOP).inner_html()
        self.publish(self.home, self.two_placements()[1:])
        page.clock.run_for(20_000)
        expect(self.part(page, TOP)).to_be_empty()
        expect(page.locator(f'[id="availability-{TOP}"] + .live-note')).to_contain_text(
            "isn’t shown any more"
        )
        expect(self.part(page)).to_contain_text("Drawing: 1 left")
        self.publish(self.home, self.two_placements()[::-1])
        page.clock.run_for(20_000)
        expect(self.part(page, TOP)).to_contain_text("Pottery: 10 left")
        self.assertEqual(self.part(page, TOP).inner_html().split(), top.split())

    def test_an_answer_for_another_address(self):
        """The address changed while the answer was on its way."""
        page = self.open(f"/?{RIGHT}-q=etch")
        held = self.hold(page)
        page.clock.run_for(20_000)
        self.wait_for(page, lambda: held)
        page.evaluate(
            """(id) => {
              history.pushState({}, "", "/?" + id + "-q=draw");
              document.getElementById("list-" + id).innerHTML = "<li>Mine</li>";
              window.changes = 0;
              new MutationObserver(() => (changes += 1)).observe(
                document.getElementById("list-" + id), { childList: true });
            }""",
            RIGHT,
        )
        for route, answer in held:
            route.fulfill(response=answer)
        page.unroute_all()
        with page.expect_response(lambda r: "draw" in r.url):
            page.clock.run_for(20_000)
        expect(self.part(page, RIGHT, "list")).to_contain_text("Drawing at night")
        self.assertEqual(page.evaluate("changes"), 1)

    def test_a_part_that_went_before_the_answer(self):
        page = self.open()
        held = self.hold(page)
        enrol(self.drawing, "Quicker", "q@example.com")
        page.clock.run_for(20_000)
        self.wait_for(page, lambda: held)
        page.evaluate(
            """(id) => {
              window.old = document.getElementById("availability-" + id);
              const other = old.cloneNode();
              other.textContent = "Another part";
              old.replaceWith(other);
            }""",
            RIGHT,
        )
        for route, answer in held:
            route.fulfill(response=answer)
        page.unroute_all()
        # A second look means that the first answer was dealt with. This one is for the new part.
        page.clock.run_for(20_000)
        expect(self.part(page)).to_contain_text("full")
        self.assertEqual(len(page.looks), 2)
        self.assertIn("1 left", page.evaluate("old.textContent"))

    @tag("browsers")
    def test_what_somebody_uses_is_left_alone(self):
        parts = {
            "link": (20, '<a href="#a">0</a>'),
            "box": (20, '<input value="0">'),
            "free": (20, "0"),
        }
        page = self.open()
        self.replace_parts(page, parts)
        page.locator("#box input").fill("Mine")
        page.locator("#link a").focus()
        parts |= {"link": (20, '<a href="#a">1</a>'), "box": (20, "1"), "free": (20, "1")}
        page.clock.run_for(20_000)
        expect(page.locator("#free")).to_have_text("1")
        expect(page.locator("#link a")).to_be_focused()
        expect(page.locator("#link")).to_have_text("0")
        page.clock.run_for(5_000)
        self.assertEqual(len(page.looks), 1)
        # It's looked at again as soon as nobody is in it.
        page.locator("#link a").blur()
        page.clock.run_for(1_000)
        expect(page.locator("#link")).to_have_text("1")
        self.assertEqual(page.locator("#box input").input_value(), "Mine")

    def test_used_after_the_look_started(self):
        parts = {"link": (20, '<a href="#a">0</a>'), "free": (20, "0")}
        page = self.open()
        self.replace_parts(page, parts)
        held = []
        page.route("**/*", lambda route: held.append(route))
        page.clock.run_for(20_000)
        self.wait_for(page, lambda: held)
        page.locator("#link a").focus()
        body = '<p id="link">1</p><p id="free">1</p>'
        held[0].fulfill(content_type="text/html", body=body)
        expect(page.locator("#free")).to_have_text("1")
        expect(page.locator("#link a")).to_be_focused()

    def test_no_longer_logged_in(self):
        """A page that everybody may see, with a layout for members."""
        self.publish(self.home, self.two_placements(members_only=True))
        make_user("member", "Mem Ber")
        self.client.login(username="member", password="example")
        page = self.open(client=self.client)
        expect(self.part(page)).to_contain_text("Drawing: 1 left")
        self.client.logout()
        page.clock.run_for(20_000)
        expect(self.part(page)).to_be_empty()
        expect(self.part(page, TOP)).to_contain_text("Pottery")

    def test_sent_to_a_login(self):
        """What was shown goes, on every part, and nothing of the other page comes in."""
        parts = {"secret": (20, "The code is 1234"), "slow": (600, "Members only")}
        page = self.open()
        self.replace_parts(page, parts)
        page.locator("#secret").evaluate("(part) => (window.part = part)")
        for answer in [
            {"status": 302, "headers": {"Location": "/cms/login/"}},
            {"status": 403, "content_type": "text/html", "body": '<p id="secret">No</p>'},
        ]:
            with self.subTest(answer=answer["status"]):
                page.goto(self.live_server_url + "/")
                self.answer(page, **answer)
                page.clock.run_for(20_000)
                expect(page.locator("#secret")).to_be_empty()
                expect(page.locator("#slow")).to_be_empty()
                expect(page.locator("#secret + .live-note a")).to_have_text("Load the page again")

    def test_what_it_costs(self):
        """Prints how much three minutes of looking takes, for one part and for three."""
        if not os.environ.get("MEASURE"):
            self.skipTest("only with MEASURE=1")
        page = add_page(self.home, SchoolPage(title="School", slug="school"))
        self.publish(page, self.two_placements())
        count = 1

        def keep(route):
            """The page with only that many live parts."""
            answer = route.fetch()
            start, *parts = answer.text().split(" data-live=")
            body = " data-live=".join([start, *parts[:count]])
            body = " data-was-live=".join([body, *parts[count:]])
            route.fulfill(response=answer, body=body)

        for count in [1, 3]:
            page = self.open("/school/")
            page.route("**/school/", keep, times=1)
            page.reload()
            self.assertEqual(page.locator("[data-live]").count(), count)
            for _ in range(9):
                page.clock.run_for(20_000)
                page.wait_for_timeout(300)
            sizes = [request.sizes() for request in page.answered]
            total = sum(s["responseBodySize"] + s["responseHeadersSize"] for s in sizes)
            print(json.dumps({"parts": count, "looks": len(page.looks), "bytes": total}))
