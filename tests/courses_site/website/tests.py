import re
import time
from html.parser import HTMLParser
from unittest import mock
from urllib.parse import parse_qs, urlencode, urlsplit

from django.core.cache import cache, caches
from django.template import Context, Template
from django.test import Client, RequestFactory, SimpleTestCase, TestCase
from wagtail.models import Page

from courses.models import Course, Enrolment, Topic
from frontroom.forms import too_many
from frontroom.seeding import make_user, make_website

from .models import ContentPage

TOP, LEFT, RIGHT = "top-block", "left-block", "right-block"


def courses(school, block_id=None, kind="courses"):
    found = {"type": kind, "value": {"school": school}}
    return {**found, "id": block_id} if block_id else found


def columns(left, right, block_id="layout", members_only=False):
    value = {"left": left, "right": right, "members_only": members_only}
    return {"type": "columns", "value": value, "id": block_id}


class Forms(HTMLParser):
    """The forms of a page, with the fields that a browser would send from each."""

    def __init__(self, text):
        super().__init__()
        self.forms, self.ids, self.labels, self.select = [], [], [], None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "form":
            self.forms.append({"attrs": attrs, "fields": []})
        elif tag == "input" and attrs.get("name"):
            self.forms[-1]["fields"].append((attrs["name"], attrs.get("value", "")))
        elif tag == "label":
            self.labels.append(attrs.get("for"))
        elif tag == "select":
            self.select = attrs["name"]
        elif tag == "option" and "selected" in attrs:
            self.forms[-1]["fields"].append((self.select, attrs["value"]))


class BlockTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        for name, school in [
            ("Pottery", "north"),
            ("Glazing", "north"),
            ("Drawing", "south"),
            ("Etching", "south"),
            ("Pottery for two", "south"),
        ]:
            slug = name.lower().replace(" ", "-")
            course = Course.objects.create(name=name, slug=slug, school=school)
            for topic in [school, slug]:
                topic, _ = Topic.objects.get_or_create(slug=topic, defaults={"name": topic})
                course.topics.add(topic)
        cls.home = make_website("Evening Classes", ContentPage(title="Home"))

    def setUp(self):
        cache.clear()  # Of how many forms were sent.
        self.client = Client(HTTP_HOST="localhost:8000")

    def publish(self, *body, aside=()):
        page = ContentPage.objects.get(pk=self.home.pk)
        page.body, page.aside = list(body), list(aside)
        page.save_revision().publish()
        return ContentPage.objects.get(pk=self.home.pk)

    def two_columns(self):
        return self.publish(
            courses("north", TOP),
            columns([courses("north", LEFT)], [courses("south", RIGHT)]),
        )

    def blocks(self, response):
        """The context of each data block on the page, by its id."""
        found = {}
        for context in response.context:
            for layer in context.dicts:
                if "records" in layer:
                    found[layer["block_id"]] = layer
        return found

    def names(self, response):
        return {i: [c.name for c in b["records"]] for i, b in self.blocks(response).items()}

    def send(self, block_id, address="/", client=None, **changes):
        sent = {"block": block_id, "course": "drawing", "name": "Mira", "email": "m@example.com"}
        return (client or self.client).post(address, {**sent, **changes})

    def search(self, response, block_id, **changes):
        """What a browser does when this block's search is sent: only its fields, no more."""
        form = next(
            f
            for f in Forms(response.content.decode()).forms
            if f["attrs"].get("action") == f"#block-{block_id}"
        )
        prefix = self.blocks(response)[block_id]["filters"].add_prefix("")
        changes = {prefix + name: value for name, value in changes.items()}
        fields = [(n, v) for n, v in form["fields"] if n not in changes]
        for name, value in changes.items():
            fields += [(name, v) for v in (value if isinstance(value, list) else [value])]
        return "/?" + urlencode(fields)


class IdentityTests(BlockTests):
    def test_each_block_has_its_own_id_and_anchor(self):
        self.two_columns()
        response = self.client.get("/")
        self.assertEqual(set(self.blocks(response)), {TOP, LEFT, RIGHT})
        page = Forms(response.content.decode())
        for block_id in [TOP, LEFT, RIGHT]:
            for element in [f"block-{block_id}", f"block-{block_id}-form", f"list-{block_id}"]:
                self.assertEqual(page.ids.count(element), 1, element)

    def test_errors_show_only_on_the_block_that_was_sent(self):
        self.two_columns()
        response = self.send(RIGHT, email="nonsense", name="Only Here")
        self.assertEqual(response.status_code, 422)
        errors = {i: bool(b["form"].errors) for i, b in self.blocks(response).items()}
        self.assertEqual(errors, {TOP: False, LEFT: False, RIGHT: True})
        self.assertContains(response, "Only Here", count=1, status_code=422)
        self.assertFalse(Enrolment.objects.exists())

    def test_a_valid_form_is_saved_once_and_confirmed_in_its_place(self):
        self.two_columns()
        response = self.send(RIGHT)
        self.assertRedirects(
            response, f"/?sent={RIGHT}#block-{RIGHT}", fetch_redirect_response=False
        )
        for _ in range(2):  # Loading the result again sends nothing.
            shown = self.client.get(response["Location"])
            sent = {i for i, b in self.blocks(shown).items() if b["is_sent"]}
            self.assertEqual(sent, {RIGHT})
        self.assertEqual(Enrolment.objects.get().course.name, "Drawing")

    def test_two_named_blocks_in_one_layout(self):
        value = {"first": {"school": "north"}, "second": {"school": "south"}}
        self.publish({"type": "pair", "value": value, "id": "pair"})
        response = self.client.get("/")
        self.assertEqual(set(self.blocks(response)), {"pair.first", "pair.second"})
        self.assertIn("block-pair.second", Forms(response.content.decode()).ids)
        self.assertEqual(self.send("pair.first").status_code, 422)  # Not a course of that school.
        self.assertEqual(self.send("pair.second").status_code, 302)

    def test_blocks_in_a_list(self):
        items = [
            {"type": "item", "value": {"school": school}, "id": school}
            for school in ["north", "south"]
        ]
        self.publish({"type": "list", "value": items, "id": "list"})
        self.assertEqual(set(self.blocks(self.client.get("/"))), {"north", "south"})
        self.assertEqual(self.send("south").status_code, 302)

    def test_a_list_from_before_items_had_ids_takes_nothing(self):
        """Such an item gets another id each time it's loaded, until the page is saved again."""
        page = self.publish()
        raw = '[{"type": "list", "value": [{"school": "south"}], "id": "list"}]'
        ContentPage.objects.filter(pk=page.pk).update(body=raw)
        self.assertEqual(set(self.blocks(self.client.get("/"))), {None})
        page = ContentPage.objects.get(pk=page.pk)
        block_id = page.body[0].value.bound_blocks[0].id
        page.save()
        self.assertEqual(set(self.blocks(self.client.get("/"))), {block_id})

    def test_new_blocks_get_ids_that_stay(self):
        """As a command that fills a site gives them, without ids."""
        columns = {
            "left": [("courses", {"school": "north"})],
            "right": [("courses", {"school": "south"})],
        }
        self.publish(("columns", columns))
        first, again = ({p.id for p in self.reload().get_data_blocks()} for _ in range(2))
        self.assertEqual(len(first), 2)
        self.assertNotIn(None, first)
        self.assertEqual(first, again)

    def reload(self):
        return ContentPage.objects.get(pk=self.home.pk)

    def test_two_stream_fields(self):
        self.publish(courses("north", TOP), aside=[courses("south", RIGHT)])
        self.assertEqual(self.send(RIGHT).status_code, 302)
        self.assertEqual(self.send(TOP).status_code, 422)

    def test_an_id_that_is_there_twice_saves_nothing(self):
        self.publish(courses("south", TOP), aside=[courses("south", TOP)])
        response = self.send(TOP)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Enrolment.objects.exists())

    def test_what_cannot_be_found_is_left_to_the_page(self):
        self.two_columns()
        for block_id in ["gone", "layout", "layout.right", ""]:
            with self.subTest(block_id=block_id):
                self.assertEqual(self.send(block_id).status_code, 200)
        self.assertFalse(Enrolment.objects.exists())
        self.assertContains(self.client.post("/", {"newsletter": 1}), "Subscribed")

    def test_moving_and_removing_blocks_after_the_form_was_loaded(self):
        self.two_columns()
        self.publish(
            columns([courses("south", RIGHT)], [courses("north", LEFT)]), courses("north", TOP)
        )
        self.assertEqual(self.send(RIGHT).status_code, 302)
        self.assertEqual(self.send(LEFT).status_code, 422)
        self.publish(courses("south", TOP))
        self.assertEqual(self.send(RIGHT).status_code, 200)
        self.assertEqual(Enrolment.objects.count(), 1)

    def test_a_layout_for_members_only(self):
        self.publish(columns([courses("south", LEFT)], [], members_only=True))
        self.assertEqual(self.send(LEFT).status_code, 200)
        self.assertFalse(Enrolment.objects.exists())
        self.client.force_login(make_user("member", "Mem Ber"))
        self.assertEqual(self.send(LEFT).status_code, 302)

    def test_a_block_without_a_form_for_this_request(self):
        self.publish(courses("south", TOP))
        with mock.patch("website.blocks.CoursesBlock.get_form", return_value=None):
            self.assertEqual(self.send(TOP).status_code, 200)
        self.assertFalse(Enrolment.objects.exists())

    def test_the_preview_saves_nothing(self):
        page = self.two_columns()
        response = page.make_preview_request(preview_mode=page.default_preview_mode)
        self.assertContains(response, f"block-{RIGHT}")
        writer = make_user("writer", "Wri Ter")
        for block_id, course in [(TOP, "pottery"), (RIGHT, "drawing")]:
            sent = {"block": block_id, "course": course, "name": "Mira", "email": "m@example.com"}
            request = RequestFactory().post("/", sent)
            request.user, request.is_preview = writer, True
            self.assertEqual(page.serve(request).status_code, 200)
        self.assertFalse(Enrolment.objects.exists())

    def test_blocks_without_a_request(self):
        page = self.two_columns()
        html = page.body[1].render({"page": page})
        self.assertIn(f'value="{RIGHT}"', html)
        self.assertIn("Drawing", page.body[1].value["right"][0].render())

    def test_a_block_beside_another_kind_of_page(self):
        """Without the mixin, a template can still pass the id, as before."""
        page = self.two_columns()
        html = page.body[0].render({"page": Page(), "block_id": "mine"})
        self.assertIn('value="mine"', html)


class SearchTests(BlockTests):
    SOUTH = ["Drawing", "Etching", "Pottery for two"]

    def test_two_searches_at_once(self):
        """One after the other, as a browser sends them. The address keeps both."""
        self.two_columns()
        address = self.search(self.client.get("/"), LEFT, q="pottery")
        address = self.search(self.client.get(address), RIGHT, q="drawing")
        response = self.client.get(address)
        self.assertEqual(
            self.names(response),
            {TOP: ["Glazing", "Pottery"], LEFT: ["Pottery"], RIGHT: ["Drawing"]},
        )
        cleared = self.client.get(self.search(response, RIGHT, q=""))
        self.assertEqual(self.names(cleared)[RIGHT], self.SOUTH)
        self.assertEqual(self.names(cleared)[LEFT], ["Pottery"])

    def test_every_choice_of_another_search_is_kept(self):
        self.two_columns()
        address = self.search(self.client.get("/"), RIGHT, topic=["drawing", "etching"])
        address = self.search(self.client.get(address), LEFT, q="glaz")
        names = self.names(self.client.get(address))
        self.assertEqual((names[LEFT], names[RIGHT]), (["Glazing"], ["Drawing", "Etching"]))

    def test_a_search_that_is_not_valid_changes_no_other(self):
        self.two_columns()
        address = self.search(self.client.get("/"), LEFT, topic="nonsense")
        blocks = self.blocks(self.client.get(address))
        errors = {i: bool(b["filters"].errors) for i, b in blocks.items()}
        self.assertEqual(errors, {TOP: False, LEFT: True, RIGHT: False})
        self.assertEqual(len(blocks[LEFT]["records"]), 2)

    def test_an_error_keeps_the_searches(self):
        self.two_columns()
        address = self.search(self.client.get("/"), LEFT, q="pottery")
        address = self.search(self.client.get(address), RIGHT, q="drawing")
        response = self.send(RIGHT, address, email="nonsense")
        self.assertEqual(response.status_code, 422)
        names = self.names(response)
        self.assertEqual((names[LEFT], names[RIGHT]), (["Pottery"], ["Drawing"]))
        self.assertEqual(self.blocks(response)[LEFT]["form"].errors, {})

    def test_the_way_back_keeps_the_searches_and_one_confirmation(self):
        self.two_columns()
        address = self.search(self.client.get("/"), LEFT, topic=["pottery", "glazing"])
        response = self.send(RIGHT, f"{address}&sent={TOP}&utm=mail")
        parts = urlsplit(response["Location"])
        self.assertEqual(
            parse_qs(parts.query), {f"{LEFT}-topic": ["pottery", "glazing"], "sent": [RIGHT]}
        )
        self.assertEqual(parts.fragment, f"block-{RIGHT}")
        # The next search leaves the confirmation behind.
        self.assertNotIn("sent", self.search(self.client.get(response["Location"]), LEFT, q="a"))

    def test_errors_win_from_an_earlier_confirmation(self):
        self.publish(courses("south", TOP))
        response = self.send(TOP, f"/?sent={TOP}", email="nonsense")
        self.assertFalse(self.blocks(response)[TOP]["is_sent"])

    def test_short_names_for_the_only_search(self):
        self.publish(courses("north", TOP))
        response = self.client.get("/?q=pottery")
        self.assertEqual(self.names(response), {TOP: ["Pottery"]})
        self.assertEqual(
            self.search(response, TOP, q="glaz", topic=["glazing"]), "/?q=glaz&topic=glazing"
        )

    def test_short_names_that_could_be_for_several(self):
        self.two_columns()
        names = self.names(self.client.get("/?q=pottery"))
        self.assertEqual(
            names, {TOP: ["Glazing", "Pottery"], LEFT: ["Glazing", "Pottery"], RIGHT: self.SOUTH}
        )

    def test_the_full_name_wins_from_the_short_one(self):
        """An address from when there were more blocks still works. The next search shortens it."""
        self.publish(courses("north", TOP))
        response = self.client.get(f"/?q=glaz&{TOP}-q=pottery")
        self.assertEqual(self.names(response), {TOP: ["Pottery"]})
        self.assertEqual(self.search(response, TOP, q="a"), "/?q=a")

    def test_the_query_tag_changes_only_this_block(self):
        self.two_columns()
        response = self.client.get(f"/?{LEFT}-q=pottery&{RIGHT}-q=a")
        context = Context({**self.blocks(response)[RIGHT], "request": response.wsgi_request})
        found = Template("{% load frontroom %}{% query q='etch' %}").render(context)
        self.assertEqual(
            parse_qs(found.replace("&amp;", "&")[1:]),
            {f"{LEFT}-q": ["pottery"], f"{RIGHT}-q": ["etch"]},
        )

    def test_the_query_tag_keeps_what_is_not_ours(self):
        self.publish(courses("north", TOP))
        for address in [f"/?utm=mail&{TOP}-q=pottery", "/?utm=mail&q=pottery"]:
            response = self.client.get(address)
            context = Context({**self.blocks(response)[TOP], "request": response.wsgi_request})
            found = Template("{% load frontroom %}{% query q='glaz' %}").render(context)
            self.assertEqual(found, "?utm=mail&amp;q=glaz")

    def test_a_link_fills_in_the_form(self):
        self.publish(courses("north", TOP))
        form = self.blocks(self.client.get("/?course=pottery&name=Mira"))[TOP]["form"]
        self.assertEqual((form["course"].value(), form["name"].value()), ("pottery", "Mira"))

    def test_a_link_fills_in_the_form_of_one_block(self):
        self.two_columns()
        blocks = self.blocks(self.client.get(f"/?course=drawing&{RIGHT}-form-course=etching"))
        values = {i: b["form"]["course"].value() for i, b in blocks.items()}
        self.assertEqual(values, {TOP: None, LEFT: None, RIGHT: "etching"})

    def test_a_search_does_not_limit_or_widen_what_can_be_sent(self):
        self.two_columns()
        address = self.search(self.client.get("/"), RIGHT, q="etching")
        self.assertEqual(self.send(RIGHT, address, course="drawing").status_code, 302)
        address = self.search(self.client.get("/"), RIGHT, topic="nonsense")
        self.assertEqual(self.send(RIGHT, address, course="pottery").status_code, 422)
        self.assertEqual(self.send(RIGHT, course="pottery").status_code, 422)

    def test_ids_and_labels(self):
        self.two_columns()
        for response in [self.client.get("/"), self.send(RIGHT, name="")]:
            page = Forms(response.content.decode())
            self.assertEqual(len(page.ids), len(set(page.ids)))
            self.assertEqual(set(page.labels) - set(page.ids), set())
            self.assertEqual(len(page.labels), 3 * 6)

    def test_the_same_page_twice_has_the_same_ids(self):
        """So that a part that updates by itself changes only when something did."""
        self.two_columns()
        first, again = (Forms(self.client.get("/").content.decode()).ids for _ in range(2))
        self.assertEqual(first, again)


class LiveTests(BlockTests):
    """What of a page looks for changes. How it does is in test_browser.py."""

    def live(self, html):
        return {i for i, tail in re.findall(r'id="([^"]+)"([^>]*)', html) if "data-live" in tail}

    def test_each_placement_has_parts_of_its_own(self):
        self.publish(
            courses("north", TOP, "seats"), columns([], [courses("south", RIGHT, "seats")])
        )
        response = self.client.get("/")
        self.assertEqual(
            self.live(response.content.decode()),
            {f"{name}-{i}" for name in ["list", "availability"] for i in [TOP, RIGHT]},
        )
        self.assertContains(response, "Drawing: 10 left")

    def test_the_preview_does_not_look_for_changes(self):
        page = self.publish(courses("south", TOP, "seats"))
        response = page.make_preview_request(preview_mode=page.default_preview_mode)
        self.assertContains(response, "Drawing: 10 left")
        self.assertEqual(self.live(response.content.decode()), set())

    def test_a_block_without_an_id_that_lasts(self):
        """Such as one that a template shows by itself. The script couldn't find it again."""
        page = self.publish(courses("south", TOP, "seats"))
        html = page.body[0].value.render_as_block({})
        self.assertIn("Drawing: 10 left", html)
        self.assertEqual(self.live(html), set())


class SaveTests(BlockTests):
    """The receipt block of this site: its own form and service, and nothing copied from the package."""

    def setUp(self):
        super().setUp()
        self.publish(
            courses("south", TOP), columns([], [courses("south", RIGHT, "receipt_courses")])
        )

    def test_the_way_to_a_receipt(self):
        response = self.send(RIGHT)
        self.assertRedirects(response, f"/receipt/{Enrolment.objects.get().code}/")

    def test_the_last_place_goes_between_the_check_and_saving(self):
        """The course is still on offer when the form is checked, and full when it's saved."""
        course = Course.objects.get(slug="drawing")
        course.places = 1
        course.save()
        Enrolment.objects.create(course=course, name="Quicker", email="q@example.com")
        address = f"/?{TOP}-q=etch"
        response = self.send(RIGHT, address)
        self.assertEqual(response.status_code, 422)
        blocks = self.blocks(response)
        self.assertEqual(
            blocks[RIGHT]["form"].errors, {"course": ["The last place has just gone."]}
        )
        self.assertEqual(blocks[RIGHT]["form"]["name"].value(), "Mira")
        self.assertEqual(blocks[TOP]["form"].errors, {})
        self.assertEqual([c.name for c in blocks[TOP]["records"]], ["Etching"])
        self.assertEqual(Enrolment.objects.get().name, "Quicker")
        self.assertEqual(self.send(RIGHT, address, course="etching").status_code, 302)

    def test_what_a_person_may_choose_depends_on_the_request(self):
        Course.objects.filter(slug="drawing").update(members_only=True)
        self.assertEqual(self.send(RIGHT).status_code, 422)
        self.client.force_login(make_user("member", "Mem Ber"))
        self.assertEqual(self.send(RIGHT).status_code, 302)

    def test_other_exceptions_are_not_hidden(self):
        with (
            mock.patch("website.forms.enrol", side_effect=RuntimeError("Broken")),
            self.assertRaisesMessage(RuntimeError, "Broken"),
        ):
            self.send(RIGHT)


class LimitTests(SimpleTestCase):
    """``lab/limits.py`` in the repository looks at the same with several processes."""

    def setUp(self):
        cache.clear()
        self.now = time.time()
        clock = mock.patch("django.core.cache.backends.locmem.time.time", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def send(self, times, who="1.1.1.1"):
        request = RequestFactory().post("/", REMOTE_ADDR=who)
        return [too_many(request, limit=3, seconds=60) for _ in range(times)]

    def test_each_form_counts_for_a_while(self):
        self.assertEqual(self.send(1), [False])
        self.now += 40
        self.assertEqual(self.send(4), [False, False, True, True])
        self.assertEqual(self.send(1, "2.2.2.2"), [False])
        # The first one is over, and only that. Those that were refused didn't start it again.
        self.now += 30
        self.assertEqual(self.send(2), [False, True])
        self.now += 100
        self.assertEqual(self.send(4), [False, False, False, True])

    def test_somebody_else_is_quicker(self):
        """The same moment: none of them sees the others when it looks."""
        with mock.patch.object(type(caches["default"]), "get_many", return_value={}):
            self.assertEqual(self.send(5), [False, False, False, True, True])
