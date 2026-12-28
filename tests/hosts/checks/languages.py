"""English and German: pages, talks and addresses for each."""

from django.test import Client, override_settings
from django.utils.translation import gettext, override
from wagtail.models import Locale

from home.models import HomePage
from talks.models import Booking, Talk

from .world import HostTests, make_pages, person, seed_talks, stored

ADDRESSES = ["/en/", "/de/", "/en/talks/", "/de/talks/", "/de/about/"]


def seed():
    make_pages()
    seed_talks(language="en")
    Talk.objects.create(title="Bienen", seats=4, is_public=True, language="de")
    Talk.objects.create(title="Geheimprobe", seats=4, language="de")
    german, _ = Locale.objects.get_or_create(language_code="de")
    for page in HomePage.objects.filter(locale__language_code="en").order_by("path"):
        copy = page.copy_for_translation(german)
        copy.title = f"{page.title} auf Deutsch"
        copy.save_revision().publish()


def home(language="en"):
    return HomePage.objects.get(depth=2, locale__language_code=language)


def placed(heading):
    words = {"heading": heading, "button": "Book", "thanks": "See you there."}
    return [stored("talks", words)]


class Always(HostTests):
    def test_each_language_has_its_own_address_and_records(self):
        for language, mine, other in [("en", "Bees", "Bienen"), ("de", "Bienen", "Bees")]:
            with self.subTest(language=language):
                self.assertContains(self.see(home(language)), f'<html lang="{language}">')
                self.assertTrue(
                    self.see(home(language)).request["PATH_INFO"].startswith(f"/{language}/")
                )
                page = self.client.get(f"/{language}/talks/")
                self.assertContains(page, mine)
                self.assertNotContains(page, other)

    def test_the_first_page_leads_to_a_language(self):
        for accepted, address in [("de", "/de/"), ("en", "/en/"), ("fr", "/en/")]:
            answer = self.client.get("/", headers={"accept-language": accepted})
            self.assertRedirects(answer, address, fetch_redirect_response=False)


class German(HostTests):
    """Somebody translates the page with the block, in Wagtail's way."""

    def setUp(self):
        super().setUp()
        self.page = home("de")
        [block] = [b for b in home().body.raw_data if b["type"] == "talks"]
        words = {"heading": "Vorträge", "button": "Buchen", "thanks": "Bis dann."}
        # The same id as in English: a copy for a translator keeps those.
        self.page.body = [*self.page.body.raw_data, {**block, "value": words}]
        self.page.save_revision().publish()
        self.block = block["id"]
        self.talk = Talk.objects.get(title="Bienen")

    def test_the_page_and_its_words(self):
        page = self.see(self.page)
        for text in ["Vorträge", "Bienen", "<button>Buchen</button>"]:
            self.assertContains(page, text)
        for text in ["Bees", "Geheimprobe", "Tea &amp; talks"]:
            self.assertNotContains(page, text)

    def test_the_way_back_is_in_german(self):
        answer = self.send(page=self.page, talk=self.talk)
        self.assertRedirects(
            answer, f"/de/?sent={self.block}#block-{self.block}", fetch_redirect_response=False
        )
        self.assertContains(self.client.get(answer["Location"]), "Bis dann.")

    def test_a_talk_in_another_language_is_refused(self):
        english = Talk.objects.get(title="Bees")
        self.assert_saves_nothing(lambda: self.send(page=self.page, talk=english), 422)
        self.assert_saves_nothing(lambda: self.send(talk=self.talk), 422)

    def test_errors_of_django_and_of_the_host(self):
        with override("de"):
            required = gettext("This field is required.")
        self.assertNotEqual(required, "This field is required.")
        wrong = self.send(page=self.page, talk=self.talk, name="")
        self.assertContains(wrong, required, status_code=422)
        Talk.objects.filter(pk=self.talk.pk).update(seats=0)
        full = self.send(page=self.page, talk=self.talk)
        self.assertContains(full, "Dieser Vortrag ist ausgebucht.", status_code=422)

    def test_what_stays_in_english(self):
        """
        A limit of Frontroom, in docs/extending.md. Markup of the host's own can avoid the first two.
        Nothing public changes the others.
        """
        wrong = self.send(page=self.page, talk=self.talk, name="")
        for text in ["Something needs correcting below.", "Leave this empty"]:
            self.assertContains(wrong, text, status_code=422)
        trapped = self.send(page=self.page, talk=self.talk, leave_empty="x")
        self.assertContains(trapped, "This couldn’t be sent.", status_code=422)
        for _ in range(20):
            answer = self.send(page=self.page, talk=self.talk, name="")
        self.assertContains(answer, "That’s a lot at once.", status_code=422)

    def test_the_preview_is_in_the_language_of_the_page(self):
        for page, mine, other in [(self.page, "Bienen", "Bees"), (self.home, "Bees", "Bienen")]:
            shown = page.make_preview_request()
            self.assertContains(shown, mine)
            self.assertNotContains(shown, other)

    def test_an_editor_in_another_language_sees_the_same_preview(self):
        self.be("ed")
        with override_settings(LANGUAGE_CODE="en"):
            shown = Client(HTTP_HOST=self.host, headers={"accept-language": "en"})
            shown.force_login(person("ed"))
            answer = shown.get(f"/admin/pages/{self.page.pk}/view_draft/")
        self.assertContains(answer, "Bienen")
        self.assertNotContains(answer, "Bees")

    def test_nothing_was_booked_twice(self):
        before = Booking.objects.count()
        self.send(page=self.page, talk=self.talk)
        self.assertEqual(Booking.objects.count(), before + 1)
