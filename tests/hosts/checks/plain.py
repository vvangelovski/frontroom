"""What ``wagtail start`` makes, and two things that many sites add: settings in Wagtail, and its own look for the login."""

from .world import HostTests, make_pages, seed_talks


def seed():
    from contact.models import Contact

    seed_talks()
    Contact.objects.create(site=make_pages(), phone="555-0199")


class Always(HostTests):
    def test_the_settings_of_the_site(self):
        address = "/admin/settings/contact/contact/"
        self.be("ada")
        self.assertContains(self.client.get(address, follow=True), "555-0199")
        self.assertContains(self.see(self.home), "Call 555-0199")
        self.be("ed")
        self.assertEqual(self.client.get(address).status_code, 302)

    def test_the_login_with_a_look_of_its_own(self):
        page = self.client.get("/admin/login/")
        self.assertContains(page, "Staff of the Evening School")
        self.assertContains(page, "keys.svg")
