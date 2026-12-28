"""A layout with streams in it, a block inside and one beside it, and code of the host's own around both."""

from unittest import mock
from urllib.parse import parse_qs, urlsplit

from django.contrib.messages import get_messages
from django.db import connection
from django.test.utils import CaptureQueriesContext

from home.models import HomePage
from talks.models import Booking, Talk

from .world import GUEST, HIDDEN, HostTests, make_pages, seed_talks, stored

MANY = ["Ants", "Bats", "Bats", "Crows", "Deer"]


def seed():
    make_pages()
    seed_talks()
    for title in MANY:
        Talk.objects.create(title=title, seats=1, is_public=True)
    page = HomePage.objects.get(slug="home")
    page.body = [*page.body.raw_data, columns()]
    page.save_revision().publish()


def columns(*talks):
    """In the middle of the right column, so that something can end up on the wrong side of it."""
    before = stored("text", '<p data-block-key="k3">Before it</p>')
    right = [before, *talks, stored("heading", "After it")]
    return stored("columns", {"left": [stored("heading", "On the left")], "right": right})


def placed(heading):
    inside = stored("talks", {"heading": heading, "on_a_page": 2})
    top = stored("talks", {"heading": f"{heading}, again", "on_a_page": 4})
    return [top, columns(inside), stored("heading", "The end")]


class Always(HostTests):
    def test_what_stands_beside_it_keeps_its_order(self):
        text = self.see(self.home).content.decode()
        found = [text.index(one) for one in ["Since 1974", "On the left", "Before it", "After it"]]
        self.assertEqual(found, sorted(found))

    def test_the_staff_action_uses_the_same_service(self):
        talk = Talk.objects.get(title="Ants")
        self.assertEqual(self.call(talk, "sam"), "One seat for Ants.")
        self.assertEqual(self.call(talk, "sam"), "Ants is full.")
        self.assertEqual(talk.bookings.count(), 1)
        self.call(Talk.objects.get(title="Crows"), "nel")
        self.assertFalse(Booking.objects.filter(talk__title="Crows").exists())

    def call(self, talk, name):
        self.be(name)
        sent = {"action": "book_for_a_caller", "_selected_action": [talk.pk]}
        answer = self.client.post("/django-admin/talks/talk/", sent)
        # The ones before it are still there, since nobody opened a page.
        return [str(message) for message in get_messages(answer.wsgi_request)][-1]


class TwoBlocks(HostTests):
    """``self.top`` is straight on the page and shows four, ``self.inside`` is in the layout and shows two."""

    def setUp(self):
        super().setUp()
        self.top, self.inside = self.blocks()

    def look(self, query=""):
        """{id of the block: its context}"""
        response = self.client.get(self.path + query)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, HIDDEN)
        self.assertNotContains(response, GUEST)
        return self.contexts(response)

    def contexts(self, response):
        layers = [layer for context in response.context for layer in context.dicts]
        return {layer["block_id"]: layer for layer in layers if "records" in layer}

    def titles(self, query=""):
        return {name: [t.title for t in one["records"]] for name, one in self.look(query).items()}

    def test_each_has_pages_of_its_own(self):
        found = self.titles()
        self.assertEqual(found[self.top], ["Ants", "Bats", "Bats", "Bees"])
        self.assertEqual(found[self.inside], ["Ants", "Bats"])
        found = self.titles(f"?{self.inside}-page=2")
        self.assertEqual(found[self.top], ["Ants", "Bats", "Bats", "Bees"])
        self.assertEqual(found[self.inside], ["Bats", "Bees"])
        # Every talk once, although two have the same title.
        seen = []
        for number in [1, 2, 3]:
            records = self.look(f"?{self.inside}-page={number}")[self.inside]["records"]
            seen += [talk.pk for talk in records]
        self.assertEqual(len(seen), len(MANY) + 1)
        self.assertEqual(len(set(seen)), len(seen))

    def test_a_search_and_a_page_beside_the_other_blocks(self):
        query = f"?{self.top}-q=bat&{self.inside}-page=3"
        found = self.titles(query)
        self.assertEqual(
            (found[self.top], found[self.inside]), (["Bats", "Bats"], ["Crows", "Deer"])
        )
        # The search on the page keeps what the other block shows, and begins at its own first page.
        search = self.look(query)[self.top]["filters"]
        self.assertEqual(search.kept_searches, [(f"{self.inside}-page", "3")])
        # So does the link to another page.
        page = self.client.get(self.path + query).content.decode()
        self.assertIn(f"{self.inside}-page=2#block-{self.inside}", page.replace("&amp;", "&"))
        self.assertIn(f"{self.top}-q=bat", page)

    def test_numbers_and_searches_that_make_no_sense(self):
        first, last = ["Ants", "Bats"], ["Crows", "Deer"]
        wanted = {"x": first, "-1": first, "0": first, "999": last, "9" * 30: last}
        for number, titles in wanted.items():
            with self.subTest(number=number):
                self.assertEqual(self.titles(f"?{self.inside}-page={number}")[self.inside], titles)
        self.assertEqual(self.titles(f"?{self.inside}-q=nothing")[self.inside], [])
        self.assertContains(
            self.client.get(f"{self.path}?{self.inside}-q=nothing"), "No talk like that."
        )

    def test_a_long_list_stays_short(self):
        with CaptureQueriesContext(connection) as few:
            self.look()
        Talk.objects.bulk_create(
            Talk(title=f"More {n}", seats=1, is_public=True) for n in range(500)
        )
        with self.assertNumQueries(len(few)):
            found = self.look()
        self.assertEqual([len(one["records"]) for one in found.values()], [4, 2])

    def test_only_the_form_that_was_sent_has_errors_and_thanks(self):
        for sent, other in [(self.top, self.inside), (self.inside, self.top)]:
            query = f"?{other}-q=bat&{sent}-page=1"
            answer = self.assert_saves_nothing(
                lambda s=sent, q=query: self.send(s, query=q, email="nonsense"), 422
            )
            found = self.contexts(answer)
            self.assertTrue(found[sent]["form"].errors)
            self.assertFalse(found[other]["form"].errors)
            self.assertEqual([t.title for t in found[other]["records"]], ["Bats", "Bats"])
            answer = self.send(sent, query=query)
            parts = urlsplit(answer["Location"])
            self.assertEqual(parts.fragment, f"block-{sent}")
            self.assertEqual(parse_qs(parts.query)[f"{other}-q"], ["bat"])
            page = self.client.get(answer["Location"])
            self.assertContains(page, "See you there.", count=1)
            self.assertTrue(self.contexts(page)[sent]["is_sent"])

    def test_own_markup_has_labels_and_errors(self):
        answer = self.send(self.inside, email="nonsense")
        text = answer.content.decode()
        form = self.contexts(answer)[self.inside]["form"]
        for field in form:
            self.assertEqual(text.count(f'<label for="{field.id_for_label}">'), 1)
            self.assertEqual(text.count(f'id="{field.id_for_label}"'), 1)
        self.assertEqual(text.count('role="alert"'), 1)

    def test_website_and_staff_share_the_rule(self):
        talk = Talk.objects.get(title="Ants")
        self.assertEqual(self.send(self.inside, talk=talk).status_code, 302)
        self.assertEqual(Always.call(self, talk, "sam"), "Ants is full.")
        self.client.logout()
        self.assert_saves_nothing(lambda: self.send(self.top, talk=talk), 422)

    def test_other_errors_are_not_hidden(self):
        broken = mock.patch("talks.forms.book", side_effect=RuntimeError("Broken"))
        with broken, self.assertRaisesMessage(RuntimeError, "Broken"):
            self.send(self.top)
