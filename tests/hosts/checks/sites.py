"""
Two schools in one Wagtail, with the same slugs. Frontroom doesn't keep them apart: ``Talk.objects.public(request)`` of the host does,
and the last class shows what happens without it.
"""

import re
from unittest import mock

from home.models import HomePage
from talks.models import Booking, Talk

from .world import HostTests, beside, make_pages, seed_talks

NORTH, SOUTH = "north.localhost", "south.localhost"
SECRET = "Ultramarine soiree"  # Of the south, and public there.


def seed():
    seed_talks(site=make_pages(NORTH, "north"))
    south = make_pages(SOUTH, "south")
    Talk.objects.create(title=SECRET, seats=3, is_public=True, site=south)


def home(name="north"):
    return HomePage.objects.get(slug=name)


class Always(HostTests):
    def test_the_same_slug_on_both(self):
        north, south = beside("about", home()), beside("about", home("south"))
        self.assertEqual(north.slug, south.slug)
        self.assertEqual(north.url_path.split("/")[-2], south.url_path.split("/")[-2])
        south.title = "About the south"
        south.save_revision().publish()
        self.assertContains(self.client.get("/about/", HTTP_HOST=SOUTH), "About the south")
        self.assertNotContains(self.client.get("/about/", HTTP_HOST=NORTH), "About the south")

    def test_the_form_of_the_host_keeps_them_apart(self):
        for host, mine, other in [(NORTH, "Bees", SECRET), (SOUTH, SECRET, "Bees")]:
            page = self.client.get("/talks/", HTTP_HOST=host)
            self.assertContains(page, mine)
            self.assertNotContains(page, other)
        talk = Talk.objects.get(title=SECRET)
        sent = {"talk": talk.pk, "name": "x", "email": "x@example.com"}
        self.assert_saves_nothing(lambda: self.client.post("/talks/", sent, HTTP_HOST=NORTH), 200)


class TwoSites(HostTests):
    """The block on the first page of both. Everything is asked for with the name of each host."""

    def setUp(self):
        super().setUp()
        self.south = home("south")
        # With the same id as in the north, as after copying the page. That mustn't matter.
        [block] = [b for b in home().body.raw_data if b["type"] == "talks"]
        self.south.body = [*self.south.body.raw_data, block]
        self.south.save_revision().publish()
        self.bees, self.secret = Talk.objects.get(title="Bees"), Talk.objects.get(title=SECRET)
        self.sides = [
            (self.home, self.bees, self.secret),
            (self.south, self.secret, self.bees),
        ]

    def test_the_list_and_the_choices(self):
        for page, mine, other in self.sides:
            shown = self.see(page)
            self.assertContains(shown, mine.title)
            self.assertNotContains(shown, other.title)
            self.assertNotContains(shown, f'<option value="{other.pk}"')

    def test_a_search_for_the_other(self):
        for page, _, other in self.sides:
            for name in ["q", f"{self.blocks()[0]}-q"]:
                shown = self.see(page, data={name: other.title})
                self.assertContains(shown, "None at the moment.")

    def test_a_link_that_fills_in_the_other(self):
        for page, _, other in self.sides:
            self.assertNotContains(
                self.see(page, data={"talk": other.pk}), "selected>" + other.title
            )

    def test_sending_a_form(self):
        for page, mine, other in self.sides:
            answer = self.assert_saves_nothing(
                lambda p=page, o=other: self.send(page=p, talk=o), 422
            )
            self.assertNotContains(answer, other.title, status_code=422)
            self.assertEqual(self.send(page=page, talk=mine).status_code, 302)
            self.assertEqual(Booking.objects.latest("pk").talk, mine)

    def test_a_live_part(self):
        """What the script asks for: the same address again, of which it takes the part by its id."""
        part = f"seats-{self.blocks()[0]}"
        for page, mine, other in self.sides:
            self.send(page=page, talk=mine)
            left = mine.seats - mine.bookings.count()
            text = self.see(page, headers={"accept": "text/html"}).content.decode()
            found = re.search(rf'<ul id="{part}" data-live="20">(.*?)</ul>', text, re.S)[1]
            self.assertIn(f"{mine.title}: {left} left", found)
            self.assertNotIn(other.title, found)

    def test_the_preview_of_each(self):
        self.be("ed")
        for page, mine, other in self.sides:
            shown = self.client.get(f"/admin/pages/{page.pk}/view_draft/")
            self.assertContains(shown, mine.title)
            self.assertNotContains(shown, other.title)

    def test_an_unknown_host_name(self):
        self.assertEqual(self.client.get("/", HTTP_HOST="evil.example.com").status_code, 400)

    def test_frontroom_does_not_keep_them_apart(self):
        """The control for all the tests above. A block that forgets the site shows and books the other's talks."""
        everything = Talk.objects.filter(is_public=True)
        with mock.patch("talks.blocks.TalksBlock.get_records", return_value=everything):
            self.assertContains(self.see(self.home), SECRET)
            self.assertEqual(self.send(talk=self.secret).status_code, 302)
