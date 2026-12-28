"""What people could do before Frontroom. Runs unchanged at every stage, on every host."""

import re

from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.test import Client

from talks.models import Booking, Talk

from .world import (
    GUEST,
    HIDDEN,
    HostTests,
    address,
    beside,
    edited,
    login_name,
    variant,
    variant_talk,
)


class Baseline(HostTests):
    def test_the_pages_of_the_website(self):
        for page in [self.home, beside("about"), beside("news")]:
            response = self.see(page)
            self.assertContains(response, f"<h1>{page.title}</h1>")
            self.assertContains(response, "css/school.css")
            self.assertNotContains(response, HIDDEN)
            self.assertNotContains(response, GUEST)

    def test_a_page_with_a_password(self):
        members = beside("members")
        asked = self.see(members)
        self.assertNotContains(asked, "Read members.")
        form = re.search(r'<form action="([^"]+)"', asked.content.decode())[1]
        self.client.post(form, {"password": "pass", "return_url": address(members)[0]})
        self.assertContains(self.see(members), "Read members.")

    def test_old_addresses_and_files(self):
        self.assertRedirects(
            self.client.get("/old/"), "/talks/", 301, fetch_redirect_response=False
        )
        self.assertIn("school", finders.find("css/school.css"))
        call_command("collectstatic", interactive=False, dry_run=True, verbosity=0)

    def test_logging_in_with_the_page_that_was_there(self):
        for start, name in [("/admin/", "ed"), ("/django-admin/", "sam")]:
            with self.subTest(start=start):
                client = Client(HTTP_HOST=self.host)
                self.assertRedirects(client.get(start), f"{start}login/?next={start}")
                sent = {"username": login_name(name), "password": name, "next": start}
                # The page again. Backroom says 422 with it, for Turbo, and Django 200.
                wrong = client.post(f"{start}login/", {**sent, "password": "x"})
                self.assertIn(wrong.status_code, (200, 422))
                self.assertNotIn("_auth_user_id", client.session)
                self.assertRedirects(client.post(f"{start}login/", sent), start)

    def test_who_gets_in_where(self):
        wanted = {
            "ada": (200, 200),
            "ed": (200, 302),
            "eva": (200, 302),
            "sam": (302, 200),
            "nel": (302, 200),
            "vic": (302, 302),
        }
        for name, expected in wanted.items():
            with self.subTest(name=name):
                self.be(name)
                found = [
                    self.client.get(path).status_code for path in ["/admin/", "/django-admin/"]
                ]
                self.assertEqual(tuple(found), expected)

    def test_an_editor_changes_a_page(self):
        about = beside("about")
        self.be("ed")
        edit = f"/admin/pages/{about.pk}/edit/"
        self.assertContains(self.client.get(edit), "Read about.")
        sent = edited(about, title="About us", **{"action-publish": "1"})
        self.assertEqual(self.client.post(edit, sent).status_code, 302)
        self.assertContains(self.see(about), "<h1>About us</h1>")
        about.refresh_from_db()
        self.assertEqual([c.block_type for c in about.body][:2], ["heading", "text"])

    def test_only_editors_change_pages(self):
        about = beside("about")
        self.be("eva")
        sent = edited(about, title="Only a draft", **{"action-publish": "1"})
        self.client.post(f"/admin/pages/{about.pk}/edit/", sent)
        about.refresh_from_db()
        self.assertEqual((about.title, about.draft_title), ("About", "Only a draft"))
        for name in ["sam", "nel", "vic"]:
            self.be(name)
            sent = edited(about, title="Not mine", **{"action-publish": "1"})
            self.client.post(f"/admin/pages/{about.pk}/edit/", sent)
            about.refresh_from_db()
            self.assertEqual(about.title, "About")

    def test_the_form_of_the_host(self):
        talk = variant_talk()
        language = getattr(variant(), "LANGUAGE", "en")
        page = self.client.get("/talks/", follow=True, headers={"accept-language": language})
        self.assertContains(page, talk.title)
        self.assertNotContains(page, HIDDEN)
        form = page.request["PATH_INFO"]
        found = self.client.get(form, {"q": "nothing like it"})
        self.assertNotContains(found, f"<li>{talk.title}")
        before = talk.bookings.count()
        sent = {"talk": talk.pk, "name": "Kim", "email": "kim@example.com"}
        for _ in range(talk.seats - before):
            self.assertRedirects(self.client.post(form, sent), form)
        self.assertContains(self.client.post(form, sent), "This talk is full.")
        self.assertEqual(talk.bookings.count(), talk.seats)

    def test_people_without_permission_change_no_records(self):
        talk = (
            Talk.objects.get(title=HIDDEN)
            if Talk.objects.filter(title=HIDDEN).count() == 1
            else Talk.objects.first()
        )
        before = talk.title
        count = Booking.objects.count()
        for name in ["ed", "nel", "vic", None]:
            self.client.logout()
            if name:
                self.be(name)
            with self.subTest(name=name):
                for path in ["", "add/", f"{talk.pk}/change/", f"{talk.pk}/delete/"]:
                    page = self.client.get(f"/django-admin/talks/talk/{path}")
                    self.assertIn(page.status_code, (302, 403))
                self.client.post(
                    f"/django-admin/talks/talk/{talk.pk}/change/", {"title": "x", "seats": 1}
                )
                self.client.post(f"/django-admin/talks/talk/{talk.pk}/delete/", {"post": "yes"})
                sent = {"action": "delete_selected", "_selected_action": [talk.pk], "post": "yes"}
                self.client.post("/django-admin/talks/talk/", sent)
                sent = {"talk": talk.pk, "name": "x", "email": "x@example.com"}
                self.client.post("/django-admin/talks/booking/add/", sent)
                talk.refresh_from_db()
                self.assertEqual(talk.title, before)
                self.assertEqual(Booking.objects.count(), count)
