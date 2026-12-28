import json
import re
from urllib.parse import parse_qs, urlsplit

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from frontroom.seeding import make_website
from frontroom.testing import GeneralChecks, Page, SiteChecks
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


class PagesTests(SiteChecks, TestCase):
    """More places than fit on a page."""

    def setUp(self):
        super().setUp()
        self.kind = Kind.objects.create(name="Kites", slug="kites")
        self.show(("places", {"heading": "Find somebody", "show_map": True}))

    def show(self, *body):
        ContentPage.objects.all().delete()
        self.page = make_website("Mends", ContentPage(title="Mends", slug="home", body=[*body]))
        self.ids = [block.id for block in self.page.body]

    def make(self, count, name="Place {:03}", **fields):
        """In an order that isn't the one of the list."""
        first = Place.objects.count()
        fields = {
            "summary": "Mends",
            "status": "published",
            "latitude": 42,
            "longitude": 21,
            **fields,
        }
        numbers = [n * 7 % count for n in range(count)] if count % 7 else range(count)
        made = Place.objects.bulk_create(
            Place(name=name.format(n), slug=f"p{first + i}", street=f"Lane {n}", **fields)
            for i, n in enumerate(numbers)
        )
        self.kind.places.add(*made)

    def look(self, address="/"):
        """What each block of the page shows: names, links, the current page, and markers."""
        response = self.client.get(address)
        self.assertEqual(response.status_code, 200, address)
        text = response.content.decode()
        found = []
        for block_id in self.ids:
            part = text.partition(f'id="block-{block_id}"')[2].partition("</section>")[0]
            nav = part.partition("<nav")[2].partition("</nav>")[0]
            current = re.findall(r'aria-current="page"[^>]*>(\d+)<', nav)
            markers = re.search(r'type="application/json">(.*?)</script>', part)
            found.append(
                {
                    "names": re.findall(r'<h3><a href="[^"]+">([^<]+)</a>', part),
                    "said": re.sub(r"<[^>]+>", "", re.search(r"role=.status.>(.*?)</p>", part)[1])
                    if "places" in part
                    else "",
                    "links": Page(nav).links,
                    "nav": nav,
                    "current": int(current[0]) if current else None,
                    "markers": [m["title"] for m in json.loads(markers[1])] if markers else [],
                    "text": part,
                }
            )
        return found

    def follow(self, part, label):
        """The address of the link to a page, as a browser would ask for it."""
        link = re.search(rf'href="([^"]+)"[^>]*>{label}<', part["nav"])[1].replace("&amp;", "&")
        self.assertIn("#block-", link)
        return "/" + link.partition("#")[0]

    def test_how_many_fit(self):
        for count, pages, said in [
            (0, 0, "0 places"),
            (1, 0, "1 place"),
            (25, 0, "25 places"),
            (26, 2, "26 places"),
        ]:
            with self.subTest(count=count):
                Place.objects.all().delete()
                self.make(count)
                [part] = self.look()
                self.assertEqual(len(part["names"]), min(count, 25))
                self.assertIn(said, part["said"])
                self.assertEqual("<nav" in part["text"], bool(pages))
                if not count:
                    self.assertIn("Nobody here does that yet", part["text"])
        [last] = self.look("/?page=2")
        self.assertEqual((last["names"], last["current"]), (["Place 025"], 2))

    def test_every_place_is_on_one_page(self):
        """Also those with the same name, whose order the database would be free to change."""
        self.make(40)
        self.make(40, name="The same")
        seen, addresses, address = [], [], "/"
        while address:
            [part] = self.look(address)
            addresses.append(address)
            self.assertLessEqual(len(part["names"]), 25)
            self.assertEqual(part["markers"], part["names"], "the map has the places of this page")
            seen += re.findall(r'href="/places/(p\d+)/"', part["text"].partition("<ul")[2])
            address = self.follow(part, "Next") if ">Next<" in part["nav"] else None
        self.assertEqual(len(addresses), 4)
        slugs = Place.objects.order_by("name", "pk").values_list("slug", flat=True)
        self.assertEqual(seen, list(slugs))
        back = self.look(self.follow(part, "Previous"))
        self.assertEqual(back[0]["current"], 3)

    def test_numbers_that_make_no_sense(self):
        self.make(60)
        first, last = self.look()[0]["names"], self.look("/?page=3")[0]["names"]
        self.assertEqual(len(last), 10)
        for page in [
            "",
            "0",
            "-1",
            "-99999",
            "abc",
            "1.5",
            "2e1",
            "%00",
            "%D9%A2",
            "None",
            "+",
            "²",
        ]:
            with self.subTest(page=page):
                [part] = self.look(f"/?page={page}")
                self.assertEqual(part["names"], first)
                self.assertNotIn("needs correcting", part["text"])
        for page in ["3", "003", "4", "99999999999999999999", "9" * 5000]:
            with self.subTest(page=page[:30]):
                self.assertEqual(self.look(f"/?page={page}")[0]["names"], last)
        self.assertEqual(self.look("/?page=2&page=3")[0]["names"], last)

    def test_it_stays_small(self):
        """As much for 2,000 places as for 26: rows, markers, links and queries."""
        costs = []
        for count in [26, 1974]:
            self.make(count)
            self.look()  # Wagtail keeps the addresses of its pages after the first time.
            with CaptureQueriesContext(connection) as queries:
                [part] = self.look("/?q=mends")
            self.assertEqual(len(part["names"]), 25)
            self.assertEqual(len(part["markers"]), 25)
            self.assertLess(len(part["text"]), 25_000)
            self.assertLessEqual(len(part["links"]), 8)
            costs.append(len(queries))
        self.assertIn("2000 places", part["said"])
        self.assertEqual(*costs)
        [middle] = self.look("/?page=40")
        self.assertLessEqual(len(middle["links"]), 8)
        Place.objects.exclude(name="Place 001").delete()
        with CaptureQueriesContext(connection) as queries:
            self.look("/?q=mends")
        self.assertEqual(len(queries), costs[0] - 1, "a query for each row, or one to count one")

    def test_a_search_goes_along(self):
        self.make(60)
        self.make(30, name="Other {}")
        [part] = self.look("/?q=other&kind=kites&utm=x")
        self.assertIn("30 places", part["said"])
        address = self.follow(part, "Next")
        self.assertEqual(
            parse_qs(urlsplit(address).query),
            {"q": ["other"], "kind": ["kites"], "utm": ["x"], "page": ["2"]},
        )
        [part] = self.look(address)
        self.assertEqual(len(part["names"]), 5)
        # A new search begins at its first page: the form doesn't send the old number.
        form = part["text"].partition("<form")[2].partition("</form>")[0]
        self.assertNotIn("page", form)
        # The first page has the short address.
        self.assertNotIn("page=", self.follow(part, "Previous"))

    def test_two_blocks(self):
        places = ("places", {"heading": "Places", "show_map": False})
        self.show(places, places)
        self.make(60)
        self.make(60, name="Kite {:03}")
        one, two = self.ids
        address = f"/?{one}-q=kite&{one}-page=2&{two}-q=place&{two}-page=3"
        top, bottom = self.look(address)
        self.assertEqual((top["current"], bottom["current"]), (2, 3))
        self.assertEqual((top["names"][0], bottom["names"][0]), ("Kite 025", "Place 050"))

        # Turning a page in one leaves the other alone.
        top, bottom = self.look(self.follow(top, "Next"))
        self.assertEqual((top["current"], bottom["current"]), (3, 3))
        self.assertEqual((top["names"][0], bottom["names"][0]), ("Kite 050", "Place 050"))

        # So does a new search, which keeps only what the other one had.
        form = top["text"].partition("<form")[2].partition("</form>")[0]
        hidden = dict(re.findall(r'type="hidden" name="([^"]+)" value="([^"]*)"', form))
        self.assertEqual(hidden, {f"{two}-q": "place", f"{two}-page": "3"})
        # And "Show all" of one.
        link = re.search(r'href="([^"]+)">Show all', top["text"])[1].replace("&amp;", "&")
        self.assertIn(f"#block-{one}", link)
        top, bottom = self.look("/" + link.partition("#")[0])
        self.assertIn("120 places", top["said"])
        self.assertEqual((top["current"], bottom["current"]), (1, 3))
        # A short number could be for both.
        self.assertEqual([part["current"] for part in self.look("/?page=2")], [1, 1])

    def test_sending_a_form_keeps_the_place(self):
        self.show(("places", {"heading": "Places", "show_map": False}), ("add_place", {}))
        self.make(60)
        address = "/?q=place&page=2"
        sent = {
            "block": self.ids[1],
            "name": "Glue",
            "kinds": [self.kind.pk],
            "summary": "Sticks.",
            "street": "Somewhere 1",
        }
        wrong = self.client.post(address, sent)
        self.assertEqual(wrong.status_code, 422)
        self.assertEqual(wrong.context["records"].number, 2)
        right = self.client.post(address, {**sent, "sent_by": "a@example.com"})
        self.assertEqual(right.status_code, 302)
        address = urlsplit(right["Location"])
        self.assertEqual(
            parse_qs(address.query), {"q": ["place"], "page": ["2"], "sent": [self.ids[1]]}
        )
        places, form = self.look(f"/?{address.query}")
        self.assertEqual(places["current"], 2)
        self.assertIn("Thank you", form["text"])

    def test_without_a_request(self):
        """As Wagtail shows a block to its own search."""
        self.make(30)
        text = self.page.body[0].render()
        self.assertEqual(text.count("<h3>"), 25)
