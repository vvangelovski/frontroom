"""What people have today. It has to be the same with Frontroom, and after taking it out again."""

from django.contrib.auth.models import User
from django.test import TestCase
from wagtail.models import Page, Site

from home.models import HomePage
from talks.models import Booking, Talk


def make_site(*body):
    Page.objects.filter(depth=2).delete()
    home = Page.objects.get(depth=1).add_child(
        instance=HomePage(title="Welcome", slug="home", body=body)
    )
    about = home.add_child(
        instance=HomePage(title="About", slug="about", body=[("heading", "Since 1974")])
    )
    Site.objects.update_or_create(hostname="localhost", defaults={"root_page": home, "port": 80})
    return home, about


class SameAsBefore(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.home, cls.about = make_site(("text", "<p>Doors open at seven.</p>"))
        cls.talk = Talk.objects.create(title="Bees", seats=1, is_public=True)
        cls.draft = Talk.objects.create(title="Secret talk", seats=5)
        User.objects.create_superuser("ada", password="ada")
        User.objects.create_user("sam", password="sam", is_staff=True)
        User.objects.create_user("vic", password="vic")

    def test_the_pages(self):
        self.assertContains(self.client.get("/", HTTP_HOST="localhost"), "Doors open at seven.")
        page = self.client.get("/about/", HTTP_HOST="localhost")
        self.assertContains(page, "Since 1974")
        self.assertContains(page, '<link rel="stylesheet" href="/static/css/school.css">')

    def test_logging_in_to_wagtail(self):
        answer = self.client.get("/admin/")
        self.assertRedirects(answer, "/admin/login/?next=/admin/")
        answer = self.client.post(
            "/admin/login/", {"username": "ada", "password": "ada", "next": "/admin/"}
        )
        self.assertRedirects(answer, "/admin/")
        self.assertContains(self.client.get(f"/admin/pages/{self.about.pk}/edit/"), "Since 1974")

    def test_who_gets_in_where(self):
        for name, pages, data in [("ada", 200, 200), ("sam", 302, 200), ("vic", 302, 302)]:
            with self.subTest(name=name):
                self.client.login(username=name, password=name)
                self.assertEqual(self.client.get("/admin/").status_code, pages)
                self.assertEqual(self.client.get("/django-admin/").status_code, data)
        self.client.logout()
        answer = self.client.get("/django-admin/")
        self.assertRedirects(answer, "/django-admin/login/?next=/django-admin/")

    def test_staff_change_a_talk(self):
        self.client.login(username="ada", password="ada")
        address = f"/django-admin/talks/talk/{self.talk.pk}/change/"
        self.assertContains(self.client.get(address), "Bees")
        self.client.post(address, {"title": "Wasps", "seats": 1, "is_public": "on"})
        self.talk.refresh_from_db()
        self.assertEqual(self.talk.title, "Wasps")

    def test_the_form_that_was_there(self):
        page = self.client.get("/talks/")
        self.assertContains(page, "Bees")
        self.assertNotContains(page, "Secret talk")
        sent = {"talk": self.talk.pk, "name": "Kim", "email": "kim@example.com"}
        self.assertRedirects(self.client.post("/talks/", sent), "/talks/")
        self.assertContains(self.client.post("/talks/", sent), "This talk is full.")
        self.assertEqual(Booking.objects.count(), 1)
