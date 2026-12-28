from html.parser import HTMLParser
from unittest import mock
from urllib.parse import parse_qs, urlencode, urlsplit

from django.test import Client, RequestFactory, TestCase
from wagtail.models import Page

from courses.models import Course, Enrolment, Topic
from frontroom.seeding import add_page, make_user, make_website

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
