"""
What each host has before Frontroom comes: people, pages, talks. The names of what's private are unusual
ones, so that a test sees them anywhere on a page.
"""

import importlib
import os
import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.cache import cache
from django.test import Client, TestCase
from wagtail import blocks
from wagtail.contrib.redirects.models import Redirect
from wagtail.models import Page, PageViewRestriction, Site
from wagtail.rich_text import RichText
from wagtail.test.utils.form_data import inline_formset, nested_form_data, rich_text, streamfield

from home.models import HomePage
from talks.models import Booking, Talk
from talks.services import book

HIDDEN = "Zanzibar rehearsal"  # A talk that isn't public.
GUEST = "Quillon Vantongeren"  # Somebody who booked. No page may say so.
PEOPLE = ["ada", "ed", "eva", "sam", "nel", "vic"]


def variant():
    """The module here for this host, such as ``checks.languages``."""
    return importlib.import_module(f"checks.{os.environ['HOST']}")


def login_name(name):
    User = get_user_model()
    return name if User.USERNAME_FIELD == "username" else f"{name}@example.com"


def person(name):
    return get_user_model().objects.get_by_natural_key(login_name(name))


def add_person(name, *groups, **options):
    User = get_user_model()
    user = User(**{User.USERNAME_FIELD: login_name(name)}, **options)
    user.set_password(name)
    user.save()
    user.groups.set(groups)
    return user


def allow(group, *names):
    """Names such as ``talks.change_talk``."""
    for name in names:
        app, codename = name.split(".")
        group.permissions.add(
            Permission.objects.get(content_type__app_label=app, codename=codename)
        )


def stored(kind, value):
    """A block as the editor stores it, also inside a layout: with an id that lasts."""
    return {"type": kind, "value": value, "id": str(uuid.uuid4())}


def make_pages(site_name="localhost", slug="home", **options):
    """A first page with three below it."""
    root = Page.objects.get(depth=1)
    texts = [("heading", "Since 1974"), ("text", '<p data-block-key="k1">Doors open at seven.</p>')]
    home = root.add_child(instance=HomePage(title="Welcome", slug=slug, body=texts, **options))
    for name in ["about", "news", "members"]:
        body = [("heading", f"All of {name}"), ("text", f'<p data-block-key="k2">Read {name}.</p>')]
        home.add_child(instance=HomePage(title=name.title(), slug=name, body=body, **options))
    site, _ = Site.objects.update_or_create(
        hostname=site_name, port=80, defaults={"root_page": home, "site_name": site_name}
    )
    for page in [home, *home.get_descendants().specific()]:
        page.save_revision().publish()
    PageViewRestriction.objects.create(
        page=home.get_children().get(slug="members"), restriction_type="password", password="pass"
    )
    return site


def seed():
    """Once, on the empty database of the host."""
    Page.objects.filter(depth=2).delete()  # Takes its site along.
    Site.objects.all().delete()
    variant().seed()
    staff, _ = Group.objects.get_or_create(name="Talks")
    allow(staff, "talks.view_talk", "talks.change_talk", "talks.view_booking", "talks.add_booking")
    allow(staff, "talks.change_booking")
    add_person("ada", is_staff=True, is_superuser=True)
    add_person("ed", Group.objects.get(name="Moderators"))  # Publishes.
    add_person("eva", Group.objects.get(name="Editors"))  # Writes, and can't publish.
    add_person("sam", staff, is_staff=True)
    add_person("nel", is_staff=True)  # Gets in, and may do nothing.
    add_person("vic")
    Redirect.objects.create(old_path="/old", redirect_link="/talks/")
    getattr(variant(), "seed_after", lambda: None)()  # What needs the people.
    book(variant_talk(), GUEST, "quillon@example.com")


def seed_talks(**options):
    Talk.objects.create(title="Bees", seats=4, is_public=True, **options)
    Talk.objects.create(title=HIDDEN, seats=5, **options)


# Looking at it


def home():
    """The page that the block goes on, with its own address and host name."""
    return getattr(variant(), "home", lambda: HomePage.objects.get(slug="home"))()


def beside(name, page=None):
    return HomePage.objects.child_of(page or home()).get(slug=name)


def address(page):
    """(path, host name)"""
    _, root, path = page.get_url_parts()
    return path, root.split("//")[1].split(":")[0]


class HostTests(TestCase):
    """On the pages of a host, as somebody who needn't know how that one names its people."""

    def setUp(self):
        cache.clear()  # Of how many forms were sent.
        self.home = home()
        self.path, self.host = address(self.home)
        self.client = Client(HTTP_HOST=self.host)

    def be(self, name):
        self.client.force_login(person(name))

    def see(self, page, **options):
        path, host = address(page)
        return self.client.get(path, HTTP_HOST=host, **options)

    def blocks(self, page=None):
        """The ids of the blocks of Frontroom on it, in their order."""
        page = HomePage.objects.get(pk=(page or self.home).pk)
        return [placed.id for placed in page.get_data_blocks()]

    def send(self, block=None, page=None, query="", **changes):
        """The form of a block, as a browser sends it."""
        path, host = address(page or self.home)
        talk = changes.pop("talk", None) or variant_talk()
        sent = {
            "block": block or self.blocks(page)[0],
            "talk": getattr(talk, "pk", talk),
            "name": "Mira",
            "email": "mira@example.com",
            **changes,
        }
        return self.client.post(path + query, sent, HTTP_HOST=host)

    def assert_saves_nothing(self, act, status):
        before = Booking.objects.count()
        response = act()
        self.assertEqual(response.status_code, status)
        self.assertEqual(Booking.objects.count(), before)
        return response


def variant_talk():
    """One with a free seat, that the block on ``home()`` shows."""
    return getattr(variant(), "talk", lambda: Talk.objects.get(title="Bees"))()


# What Wagtail's editor sends


def as_sent(block, value):
    if isinstance(block, blocks.StreamBlock):
        found = streamfield([(c.block_type, as_sent(c.block, c.value)) for c in value])
        for number, child in enumerate(value):
            found[str(number)]["id"] = child.id
        return found
    if isinstance(block, blocks.StructBlock):
        return {name: as_sent(child, value[name]) for name, child in block.child_blocks.items()}
    if isinstance(value, RichText):
        return rich_text(value.source)
    return "" if value is None else str(value)


def edited(page, body=None, **changes):
    """All that the form to edit ``page`` sends, with another body if there's one."""
    body = page.body if body is None else body
    return nested_form_data(
        {
            "title": page.title,
            "slug": page.slug,
            "body": as_sent(page.body.stream_block, body),
            "comments": inline_formset([]),
            **changes,
        }
    )


def is_installed(name):
    return name in settings.INSTALLED_APPS
