"""
Checks that every one of these sites has to pass. In website/tests.py::

    class Checks(GeneralChecks, TestCase):
        seeds = ["seed_places", "seed_website"]
        roles = {"admin": ["/cms/", "/data/"], "owner": ["/data/"], "writer": ["/cms/"]}
        hidden = ["Not published yet"]  # Texts of records that strangers may not see.
"""

import shutil
import tempfile
from html.parser import HTMLParser
from io import StringIO
from urllib.parse import urldefrag, urljoin, urlsplit

from django.conf import settings
from django.contrib import admin
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, override_settings
from django.urls import NoReverseMatch, reverse
from wagtail.models import Page as WagtailPage

from .seeding import PASSWORD

HOST = "localhost:8000"


class Page(HTMLParser):
    """What the checks look at on one page."""

    def __init__(self, text):
        super().__init__()
        self.links, self.ids, self.labels, self.boxes = [], [], [], []
        self.headings, self.without_alt = 0, []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "a" and attrs.get("href"):
            self.links.append(attrs["href"])
        elif tag == "h1":
            self.headings += 1
        elif tag == "img" and "alt" not in attrs:
            self.without_alt.append(attrs.get("src"))
        elif tag == "label":
            self.labels.append(attrs.get("for"))
        elif tag in ("input", "select", "textarea"):
            is_shown = attrs.get("type") not in ("hidden", "submit")
            if is_shown and "aria-label" not in attrs:
                self.boxes.append(attrs.get("id") or attrs.get("name"))


class SiteChecks:
    seeds = []
    roles = {}
    hidden = []
    start = "/"

    @classmethod
    def setUpClass(cls):
        media = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, media, ignore_errors=True)
        cls._changed = override_settings(
            DEBUG=True,
            MEDIA_ROOT=media,
            PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
        )
        cls._changed.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._changed.disable()

    @classmethod
    def setUpTestData(cls):
        for name in cls.seeds:
            call_command(name, stdout=StringIO())

    def setUp(self):
        cache.clear()  # Of how many forms were sent.
        self.client = Client(HTTP_HOST=HOST)

    def log_in(self, name, going_to=""):
        """Where they end up, after all redirects."""
        self.client = Client(HTTP_HOST=HOST)
        response = self.client.post(
            reverse("wagtailadmin_login"),
            {"username": name, "password": PASSWORD, "next": going_to},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        return response.request["PATH_INFO"]

    def buttons(self, obj):
        """The ``object_actions`` on the page of ``obj`` in Backroom: {label: address}."""
        opts = obj._meta
        address = reverse(f"admin:{opts.app_label}_{opts.model_name}_change", args=[obj.pk])
        page = self.client.get(address)
        return {str(button.label): button.url for button in page.context["actions"]}

    def press(self, obj, label):
        """Presses one, as the person who's logged in, and loads ``obj`` again."""
        buttons = self.buttons(obj)
        self.assertIn(label, buttons)
        response = self.client.post(buttons[label], follow=True)
        self.assertEqual(response.status_code, 200)
        obj.refresh_from_db()


class GeneralChecks(SiteChecks):
    """Subclass this once for each site."""

    def test_people_get_into_their_own_admins_only(self):
        for name, admins in self.roles.items():
            for going_to in ["", "/cms/", "/data/"]:
                with self.subTest(name=name, going_to=going_to):
                    place = self.log_in(name, going_to)
                    self.assertEqual(place, going_to if going_to in admins else admins[0])
                    if going_to:
                        # The same when they're logged in already, and never in circles.
                        again = self.client.get(going_to, follow=True)
                        self.assertEqual(again.request["PATH_INFO"], place)

    def test_the_migrations_are_up_to_date(self):
        """Without this, the tests can pass on a rule that the database never got."""
        try:
            call_command("makemigrations", check=True, dry_run=True, stdout=StringIO())
        except SystemExit:
            self.fail("Models changed. Run makemigrations.")

    def test_strangers_have_to_log_in(self):
        for address in ["/cms/", "/data/"]:
            response = self.client.get(address, follow=True)
            self.assertEqual(response.request["PATH_INFO"], "/cms/login/")

    def test_the_website(self):
        """Follows every link that a stranger can find."""
        waiting, seen = [self.start], set()
        while waiting and len(seen) < 400:
            address = waiting.pop()
            if address in seen:
                continue
            seen.add(address)
            with self.subTest(address=address):
                response = self.client.get(address, follow=True)
                self.assertEqual(response.status_code, 200)
                if "html" not in response["Content-Type"]:
                    continue
                text = response.content.decode()
                for secret in self.hidden:
                    self.assertNotIn(secret, text)
                page = Page(text)
                self.assertEqual(page.headings, 1, "one <h1>")
                self.assertEqual(page.without_alt, [], "pictures without alt")
                self.assertEqual(set(page.boxes) - set(page.labels), set(), "no label")
                twice = {i for i in page.ids if page.ids.count(i) > 1}
                self.assertEqual(twice, set(), "ids used twice")
                for link in page.links:
                    if link.startswith("#"):
                        self.assertIn(link[1:], page.ids, "a link to nowhere")
                        continue
                    target, _ = urldefrag(urljoin(f"http://{HOST}{address}", link))
                    parts = urlsplit(target)
                    if parts.netloc == HOST and not parts.path.startswith(
                        ("/cms/", "/data/", settings.MEDIA_URL, settings.STATIC_URL)
                    ):
                        rest = f"?{parts.query}" if parts.query else ""
                        waiting.append(f"{parts.path}{rest}")
        self.assertGreater(len(seen), 1)

    def test_the_pages_in_wagtail(self):
        """The list of all pages, and for each page its own list and its form, for each role."""
        root = WagtailPage.get_first_root_node()
        for name, admins in self.roles.items():
            if "/cms/" not in admins:
                continue
            self.log_in(name)
            addresses = ["/cms/", reverse("wagtailadmin_explore_root")]
            for page in root.get_descendants():
                addresses.append(reverse("wagtailadmin_explore", args=[page.pk]))
                addresses.append(reverse("wagtailadmin_pages:edit", args=[page.pk]))
            for address in addresses:
                with self.subTest(name=name, address=address):
                    self.assertEqual(self.client.get(address, follow=True).status_code, 200)

    def test_the_data_pages(self):
        """Each list and form opens for each role, or is refused. Nothing breaks."""
        for name, admins in self.roles.items():
            if "/data/" not in admins:
                continue
            self.log_in(name)
            self.assertEqual(self.client.get("/data/").status_code, 200)
            for model in admin.site._registry:
                names = f"admin:{model._meta.app_label}_{model._meta.model_name}"
                # The one a stranger to it would try, too.
                one = model._default_manager.first()
                for page, args in [("changelist", []), ("add", []), ("change", [one])]:
                    if args == [None]:
                        continue
                    try:
                        address = reverse(f"{names}_{page}", args=[o.pk for o in args])
                    except NoReverseMatch:
                        continue
                    with self.subTest(name=name, address=address):
                        response = self.client.get(address)
                        self.assertIn(response.status_code, (200, 302, 403))
