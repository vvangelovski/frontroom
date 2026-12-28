"""What docs/existing-site.md adds. Not found by itself: ``manage.py test school.after_tests``."""

import re

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from talks.models import Booking, Talk

from .tests import make_site


class BlockTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.home, _ = make_site(("text", "<p>Doors.</p>"), ("talks", {"heading": "This month"}))
        cls.talk = Talk.objects.create(title="Bees", seats=1, is_public=True)
        cls.draft = Talk.objects.create(title="Secret talk", seats=5)
        cls.block = f"{cls.home.body[1].id}"

    def setUp(self):
        cache.clear()

    def send(self, **changes):
        sent = {"block": self.block, "talk": self.talk.pk, "name": "Kim", "email": "k@example.com"}
        return self.client.post("/", {**sent, **changes}, HTTP_HOST="localhost")

    def test_the_block_on_the_page(self):
        page = self.client.get("/", HTTP_HOST="localhost")
        for text in ["Doors.", "This month", "Bees", f'id="block-{self.block}"', "css/school.css"]:
            self.assertContains(page, text)
        self.assertNotContains(page, "Secret talk")

    def test_the_last_seat(self):
        self.assertRedirects(
            self.send(), f"/?sent={self.block}#block-{self.block}", fetch_redirect_response=False
        )
        again = self.send(name="Lee")
        self.assertContains(again, "This talk is full.", status_code=422)
        self.assertContains(again, 'value="Lee"', status_code=422)
        self.assertEqual(Booking.objects.count(), 1)

    def test_what_strangers_cannot_send(self):
        self.assertEqual(self.send(talk=self.draft.pk).status_code, 422)
        self.assertEqual(self.send(leave_empty="x").status_code, 422)
        self.assertEqual(Booking.objects.count(), 0)

    def test_people_do_not_see_the_trap(self):
        with open("school/static/css/school.css") as styles:
            self.assertIn(".field-leave_empty", styles.read())

    def test_the_link_in_wagtail(self):
        User.objects.create_superuser("ada", password="ada")
        self.client.login(username="ada", password="ada")
        self.assertContains(self.client.get("/admin/"), '"url": "/django-admin/"')


class BackroomTests(TestCase):
    def test_it_draws_the_old_address(self):
        User.objects.create_superuser("ada", password="ada")
        self.client.login(username="ada", password="ada")
        page = self.client.get("/django-admin/talks/talk/").content.decode()
        self.assertTrue(re.search(r"/static/backroom/", page))
