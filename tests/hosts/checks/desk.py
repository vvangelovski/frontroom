"""
An admin with rules of its own: a list that hides some, an action with a permission, fields that nobody writes, records that are
locked, a view beside them, and a second ``AdminSite`` with other rules for who gets in.
"""

from django.contrib.auth.models import Group

from talks.models import Booking, Talk

from .world import GUEST, HostTests, add_person, allow, make_pages, seed_talks

START = "/django-admin/talks/booking/"
ADDRESSES = ["/desk/", "/desk/talks/talk/", f"{START}names/"]


def seed():
    make_pages()
    seed_talks()


def seed_after():
    door = Group.objects.create(name="Desk")
    allow(door, "talks.view_talk")
    add_person("dee", door)
    allow(Group.objects.get(name="Talks"), "talks.welcome_guest")
    helper = Group.objects.create(name="Helpers")
    allow(helper, "talks.view_booking", "talks.change_booking")
    add_person("hal", helper, is_staff=True)
    over = Talk.objects.create(title="Last year", seats=5, is_public=False, is_over=True)
    Booking.objects.create(talk=over, name="From Last Year", email="old@example.com")


class Always(HostTests):
    def setUp(self):
        super().setUp()
        self.guest = Booking.objects.get(name=GUEST)
        self.old = Booking.objects.get(name="From Last Year")

    def change(self, booking, **changes):
        sent = {"talk": booking.talk_id, "name": booking.name, "email": booking.email, **changes}
        return self.client.post(f"{START}{booking.pk}/change/", sent)

    def act(self, *bookings, action="welcome"):
        sent = {"action": action, "_selected_action": [b.pk for b in bookings]}
        return self.client.post(START, sent, follow=True)

    def test_the_list_hides_what_is_over(self):
        for name, sees_it in [("sam", False), ("ada", True)]:
            self.be(name)
            for path in [START, f"{START}?q=", f"{START}?talk__is_over__exact=1", f"{START}names/"]:
                found = "From Last Year" in self.client.get(path, follow=True).content.decode()
                self.assertFalse(found and not sees_it, (name, path))
            self.assertEqual("From Last Year" in self.client.get(START).content.decode(), sees_it)
            page = self.client.get(f"{START}{self.old.pk}/change/")
            self.assertEqual(page.status_code, 200 if sees_it else 302)

    def test_the_action_and_its_permission(self):
        self.be("hal")
        self.assertNotContains(self.client.get(START), "They&#x27;re here")
        self.act(self.guest)
        self.guest.refresh_from_db()
        self.assertFalse(self.guest.is_there)

        self.be("sam")
        self.assertContains(self.client.get(START), "They&#x27;re here")
        self.assertContains(
            self.act(self.guest, self.old), "1 are here."
        )  # Not the one that's hidden.
        self.guest.refresh_from_db()
        self.old.refresh_from_db()
        self.assertEqual((self.guest.is_there, self.old.is_there), (True, False))

    def test_fields_that_nobody_writes(self):
        self.be("sam")
        page = self.client.get(f"{START}{self.guest.pk}/change/")
        self.assertContains(page, self.guest.code)
        self.assertNotContains(page, 'name="code"')
        self.assertEqual(
            self.change(self.guest, name="New", code="mine", is_there="on").status_code, 302
        )
        code = self.guest.code
        self.guest.refresh_from_db()
        self.assertEqual(
            (self.guest.name, self.guest.code, self.guest.is_there), ("New", code, False)
        )

    def test_a_record_that_is_locked(self):
        self.be("sam")
        Booking.objects.filter(pk=self.guest.pk).update(is_there=True)
        self.assertEqual(self.client.get(f"{START}{self.guest.pk}/change/").status_code, 200)
        self.assertEqual(self.change(self.guest, name="New").status_code, 403)
        self.guest.refresh_from_db()
        self.assertEqual(self.guest.name, GUEST)

    def test_the_view_beside_it(self):
        for name, status in [("sam", 200), ("nel", 403), ("vic", 302), (None, 302)]:
            self.client.logout()
            if name:
                self.be(name)
            self.assertEqual(self.client.get(f"{START}names/").status_code, status, name)

    def test_the_second_admin_lets_in_its_own_people(self):
        for name, desk, first in [("dee", 200, 302), ("sam", 302, 200), ("ada", 302, 200)]:
            self.be(name)
            self.assertEqual(self.client.get("/desk/").status_code, desk, name)
            self.assertEqual(self.client.get("/desk/talks/talk/").status_code, desk, name)
            self.assertEqual(self.client.get("/django-admin/").status_code, first, name)
        self.be("dee")
        self.assertContains(self.client.get("/desk/"), "The desk")
        self.assertEqual(self.client.get("/desk/talks/booking/").status_code, 404)


class WithBackroom(HostTests):
    def test_both_are_drawn_by_backroom(self):
        for name, address in [("sam", "/django-admin/"), ("dee", "/desk/")]:
            self.be(name)
            page = self.client.get(f"{address}talks/talk/")
            self.assertContains(page, "/static/backroom/")
            self.assertContains(page, f'href="{address}')

    def test_wagtails_link_leads_to_the_first_and_knows_only_staff_status(self):
        """Somebody who gets in with a rule of the host's own needs a menu item of the host's own."""
        page = lambda: self.client.get("/admin/").content.decode()  # noqa: E731
        self.be("ada")
        self.assertIn('"url": "/django-admin/"', page())
        self.assertNotIn('"url": "/desk/"', page())
