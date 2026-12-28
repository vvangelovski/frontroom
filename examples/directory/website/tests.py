from django.test import TestCase

from frontroom.testing import GeneralChecks, SiteChecks
from places.models import Kind, Place

from .models import ContentPage

SEEDS = ["seed_places", "seed_website"]


class Checks(GeneralChecks, TestCase):
    seeds = SEEDS
    roles = {
        "admin": ["/cms/", "/data/"],
        "editor": ["/data/"],
        "owner": ["/data/"],
        "writer": ["/cms/"],
    }
    hidden = ["Quiet Fans", "somebody@example.com"]


class DirectoryTests(SiteChecks, TestCase):
    seeds = SEEDS

    def names(self, address):
        block = self.client.get(address).context["records"]
        return {place.name for place in block}

    def test_search(self):
        self.assertEqual(self.names("/?q=watch"), {"Tick"})
        self.assertEqual(self.names("/?q=karpos"), set())  # SQLite knows no accents.
        self.assertEqual(self.names("/?q=bicycle+karpo"), {"Spoke and Stitch"})
        self.assertEqual(self.names("/?kind=shoes"), {"The Patient Cobbler"})
        self.assertEqual(self.names("/?kind=nonsense").__len__(), 7)

    def test_a_stranger_sends_a_place_and_an_editor_publishes_it(self):
        page = ContentPage.objects.get(slug="add")
        sent = {
            "block": page.body[0].id,
            "name": "<b>Glue</b> & Co",
            "kinds": [Kind.objects.get(slug="furniture").pk],
            "summary": "Everything sticks.",
            "street": "Somewhere 1",
            "sent_by": "sender@example.com",
            # Not in the form, so these do nothing.
            "status": "published",
            "owner": 1,
        }
        self.assertEqual(self.client.post("/add/", sent).status_code, 302)
        place = Place.objects.get(sent_by="sender@example.com")
        self.assertEqual((place.status, place.owner), ("submitted", None))
        self.assertEqual(self.client.get(place.get_absolute_url()).status_code, 404)
        self.log_in("editor")
        address = f"/data/places/place/{place.pk}/change/"
        self.assertContains(self.client.get(address), "sender@example.com")
        self.press(place, "Publish")
        page = self.client.get(place.get_absolute_url())
        self.assertContains(page, "&lt;b&gt;Glue")
        self.assertNotContains(page, "sender@example.com")

    def test_programs_that_fill_in_everything(self):
        page = ContentPage.objects.get(slug="add")
        before = Place.objects.count()
        sent = {
            "block": page.body[0].id,
            "name": "Spam",
            "kinds": [Kind.objects.first().pk],
            "summary": "Buy",
            "street": "Now",
            "sent_by": "a@example.com",
            "leave_empty": "https://example.com",
        }
        self.assertEqual(self.client.post("/add/", sent).status_code, 422)
        self.assertEqual(Place.objects.count(), before)

    def test_owners_change_only_their_own_and_only_what_is_theirs(self):
        self.log_in("owner")
        own, other = Place.objects.get(slug="two-wheels-up"), Place.objects.get(slug="tick")
        self.assertEqual(self.client.get(f"/data/places/place/{other.pk}/change/").status_code, 302)
        address = f"/data/places/place/{own.pk}/change/"
        page = self.client.get(address)
        self.assertNotContains(page, "For the editors")
        sent = {
            "name": "Two Wheels Up",
            "kinds": [own.kinds.first().pk],
            "summary": "Now with coffee.",
            "street": own.street,
            "slug": "stolen",
            "owner": "",
        }
        self.assertEqual(self.client.post(address, sent).status_code, 302)
        own.refresh_from_db()
        self.assertEqual((own.summary, own.slug), ("Now with coffee.", "two-wheels-up"))
        self.assertEqual(own.owner.username, "owner")
        self.assertEqual(own.status, "published")
