"""
What a host does and has, without what may differ: times, tokens, and how a page of an admin looks. The tests
compare it before Frontroom, with it, and after taking it out.
"""

import json
import re

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import Client
from django.urls import Resolver404, resolve
from wagtail.models import Page, Revision, Site

from talks.models import Booking, Talk
from talks.services import TalkFull, book

from .world import GUEST, PEOPLE, address, person, variant

COUNTED = [
    "wagtailcore.Page",
    "wagtailcore.Revision",
    "wagtailcore.Site",
    "wagtailcore.GroupPagePermission",
    "wagtailredirects.Redirect",
    "auth.Group",
    "talks.Talk",
    "talks.Booking",
]


def admin_addresses():
    found = ["/admin/", "/admin/pages/", "/admin/reports/site-history/", "/admin/redirects/"]
    for page in Page.objects.filter(depth=2):  # Each site's own first page.
        found += [f"/admin/pages/{page.pk}/", f"/admin/pages/{page.pk}/edit/"]
    found += ["/admin/sites/", "/admin/users/", "/django-admin/"]
    # Not what people book later on.
    for model, records in [
        (Talk, Talk.objects.all()),
        (Booking, Booking.objects.filter(name=GUEST)),
    ]:
        start = f"/django-admin/talks/{model._meta.model_name}/"
        found += [start, f"{start}add/", *(f"{start}{one.pk}/change/" for one in records)]
    return found + getattr(variant(), "ADDRESSES", [])


def take():
    with transaction.atomic():
        found = {
            "addresses": look_at_addresses(),
            "pages": look_at_pages(),
            "revisions": {
                str(r.pk): [r.object_id, r.content["title"], json.loads(r.content["body"])]
                for r in Revision.page_revisions.order_by("pk")
            },
            "people": look_at_people(),
            "counts": {name: apps.get_model(name).objects.count() for name in COUNTED},
            "service": use_service(),
        }
        transaction.set_rollback(True)
    return found


def look_at_addresses():
    """{address and person: [view, status, where it leads]}"""
    found = {}
    host = Site.objects.first().hostname
    for name in [None, *PEOPLE]:
        client = Client(HTTP_HOST=host)
        if name:
            client.force_login(person(name))
        for path in [*admin_addresses(), "/old/", "/talks/"]:
            answer = client.get(path)
            leads_to = answer.get("Location", "")
            found[f"{path} {name}"] = [view_name(path), answer.status_code, leads_to]
    return found


def view_name(path):
    try:
        return resolve(path).view_name
    except Resolver404:
        return None


def look_at_pages():
    found = {}
    for page in Page.objects.filter(depth__gt=1).order_by("path").specific():
        path, host = address(page)
        answer = Client(HTTP_HOST=host).get(path)
        text = answer.content.decode()
        found[str(page.pk)] = {
            "address": [host, path, answer.status_code],
            "title": page.title,
            "live": page.live,
            "changed": page.has_unpublished_changes,
            "published": list(page.body.raw_data),
            "draft": list(page.get_latest_revision_as_object().body.raw_data),
            "frame": re.findall(
                r"<html[^>]*>|<title>.*?</title>|<header>.*?</header>|<h1>.*?</h1>", text
            ),
            "styles": re.findall(r'<link rel="stylesheet"[^>]*href="([^"]+)"', text),
        }
    return found


def look_at_people():
    """What each may do, in Django and with each page."""
    found = {}
    for name in PEOPLE:
        user = get_user_model().objects.get(pk=person(name).pk)
        pages = {}
        for page in Page.objects.filter(depth__gt=1):
            may = page.permissions_for_user(user)
            pages[page.pk] = [may.can_edit(), may.can_publish(), may.can_delete()]
        found[name] = [user.is_staff, user.is_superuser, sorted(user.get_all_permissions()), pages]
    return json.loads(json.dumps(found))


def use_service():
    """Until a talk is full."""
    talk = (
        Talk.objects.get(title="Bees")
        if Talk.objects.filter(title="Bees").count() == 1
        else Talk.objects.first()
    )
    said = []
    for number in range(talk.seats + 1):
        try:
            book(talk, f"Person {number}", "p@example.com")
            said.append("in")
        except TalkFull:
            said.append("full")
    return said
