"""For the commands that fill an example. The accounts have a known password, so DEBUG only."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management.base import CommandError
from wagtail.models import Page, Site

PASSWORD = "example"


def check_debug():
    if not settings.DEBUG:
        raise CommandError("The accounts have a known password, so this needs DEBUG.")


def make_group(name, permissions):
    """``permissions`` is such as {"places.place": "view change"}."""
    group = Group.objects.create(name=name)
    for label, verbs in permissions.items():
        app, model = label.split(".")
        for verb in verbs.split():
            group.permissions.add(
                Permission.objects.get(content_type__app_label=app, codename=f"{verb}_{model}")
            )
    return group


def make_user(username, name, groups=(), staff=False, superuser=False):
    """Wagtail's page "Account" can't be saved without a name and an address."""
    first, _, last = name.partition(" ")
    user = get_user_model().objects.create_user(
        username,
        f"{username}@example.com",
        PASSWORD,
        first_name=first,
        last_name=last or "Example",
        is_staff=staff or superuser,
        is_superuser=superuser,
    )
    user.groups.set(Group.objects.filter(name__in=groups))
    if missing := set(groups) - {group.name for group in user.groups.all()}:
        raise CommandError(f"There are no such groups: {missing}")
    return user


def make_website(name, home, port=8000):
    """Puts ``home``, a page that isn't saved yet, in the place of Wagtail's welcome page."""
    for page in Page.objects.filter(depth=2):
        page.delete()
    home = Page.objects.get(depth=1).add_child(instance=home)
    home.save_revision().publish()
    Site.objects.all().delete()
    Site.objects.create(
        hostname="localhost",
        port=port,
        site_name=name,
        root_page=home,
        is_default_site=True,
    )
    # Wagtail's own names are easily confused with those of the roles for the data.
    Group.objects.filter(name="Editors").update(name="Website writers")
    Group.objects.filter(name="Moderators").update(name="Website publishers")
    return home


def add_page(parent, page):
    page = parent.add_child(instance=page)
    page.save_revision().publish()
    return page
