"""Two sites in two languages each. The block goes on the German page of the second site, where everything can go wrong at once."""

from wagtail.models import Locale

from home.models import HomePage
from talks.models import Talk

from .sites import NORTH, SOUTH
from .world import HostTests, make_pages, seed_talks

LANGUAGE = "de"
MINE = "Bienen"
OTHERS = {"north, de": "Nordlicht", "south, en": "Southern bees", "north, en": "Bees"}


def seed():
    north, south = make_pages(NORTH, "north"), make_pages(SOUTH, "south")
    seed_talks(site=north, language="en")
    for title, site, language in [
        (MINE, south, "de"),
        ("Nordlicht", north, "de"),
        ("Southern bees", south, "en"),
    ]:
        Talk.objects.create(title=title, seats=4, is_public=True, site=site, language=language)
    german, _ = Locale.objects.get_or_create(language_code="de")
    for page in HomePage.objects.filter(locale__language_code="en").order_by("path"):
        page.copy_for_translation(german).save_revision().publish()


def home(slug="south", language="de"):
    english = HomePage.objects.get(slug=slug, locale__language_code="en")
    return english.get_translation(Locale.objects.get(language_code=language))


def talk():
    return Talk.objects.get(title=MINE)


class Always(HostTests):
    def test_four_first_pages(self):
        self.assertEqual((self.host, self.path), (SOUTH, "/de/"))
        for host in [NORTH, SOUTH]:
            for language in ["en", "de"]:
                page = self.client.get(f"/{language}/", HTTP_HOST=host)
                self.assertContains(page, f'<html lang="{language}">')

    def test_the_form_of_the_host(self):
        page = self.client.get("/de/talks/")
        self.assertContains(page, MINE)
        for title in OTHERS.values():
            self.assertNotContains(page, title)


class GermanSouth(HostTests):
    def test_only_its_own_talks(self):
        page = self.see(self.home)
        self.assertContains(page, f"{MINE}: ")
        for title in OTHERS.values():
            self.assertNotContains(page, title)
        self.be("ed")
        preview = self.client.get(f"/admin/pages/{self.home.pk}/view_draft/")
        self.assertContains(preview, f"{MINE}: ")
        for title in OTHERS.values():
            self.assertNotContains(preview, title)

    def test_the_others_are_refused(self):
        for where, title in OTHERS.items():
            with self.subTest(where=where):
                other = Talk.objects.get(title=title)
                answer = self.assert_saves_nothing(lambda o=other: self.send(talk=o), 422)
                self.assertNotContains(answer, title, status_code=422)

    def test_the_way_back(self):
        block = self.blocks()[0]
        answer = self.send(query="?q=bie")
        self.assertEqual(answer["Location"], f"/de/?q=bie&sent={block}#block-{block}")
        self.assertContains(self.client.get(answer["Location"]), 'role="status"')

    def test_the_block_is_on_this_page_only(self):
        for slug, language in [("south", "en"), ("north", "de"), ("north", "en")]:
            page = home(slug, language)
            self.assert_saves_nothing(lambda p=page: self.send(self.blocks()[0], page=p), 200)
