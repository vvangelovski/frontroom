"""
Who may see which booking on the website. There are two ways in:

- An account. It has all bookings that were made with it.
- A private link from an email. It has one booking, and never a list.

Every page, every look of an open page and every form asks here, and asks the database each time. So a
link that's stopped is stopped for the pages that are open too.
"""

import logging
from dataclasses import dataclass
from datetime import timedelta

from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone
from wagtail.models import Site

from frontroom.forms import too_many

from .models import AccessEntry, Booking, PrivateLink

log = logging.getLogger(__name__)
What = AccessEntry.What
LINKS = "booking_links"  # In the session: the numbers of links, never their secrets.
MOST_LINKS = 10


@dataclass(frozen=True)
class Visit:
    """Somebody who may see ``booking``, and why."""

    booking: Booking
    site: Site
    user: object = None
    link: PrivateLink | None = None

    def may(self, fresh):
        """Whether that still holds, for ``booking.hold()``."""
        if not Booking.objects.on_site(self.site).filter(pk=fresh.pk).exists():
            return False
        if self.user:
            return fresh.customer_id == self.user.pk
        return fresh.links.valid().filter(pk=self.link.pk).exists()


def bookings(request):
    found = Booking.objects.on_site(Site.find_for_request(request))
    return found.select_related("service", "stylist")


def own(request):
    """The list of an account. ``None`` without one: a link has no list."""
    if not request.user.is_authenticated:
        return None
    return bookings(request).filter(customer=request.user)


def read_number(text):
    return int(text) if text.isascii() and text.isdigit() and len(text) < 19 else None


def find(request):
    """
    The booking that the address names with ``?booking=12``, or ``None`` if this isn't theirs. The
    number isn't a secret and opens nothing.
    """
    number = read_number(request.GET.get("booking", ""))
    if number is None:
        return None
    site = Site.find_for_request(request)
    mine = own(request)
    if mine is not None and (booking := mine.filter(pk=number).first()):
        return Visit(booking, site, user=request.user)
    if link := links(request).filter(booking=number).first():
        return Visit(bookings(request).get(pk=link.booking_id), site, link=link)
    return None


def links(request):
    """Those that this browser has opened, if they still work."""
    return PrivateLink.objects.valid().filter(
        pk__in=request.session.get(LINKS, []), booking__in=bookings(request)
    )


def first(request):
    """
    The number to begin with, for an address without one: that of their link, or their next booking.
    The page then goes on to the address with it. Otherwise a page that's open would change to
    another booking as soon as this one is cancelled.
    """
    if link := links(request).first():
        return link.booking_id
    mine = own(request)
    if mine is None:
        return None
    coming = mine.filter(status=Booking.Status.BOOKED, ends__gt=timezone.now())
    return coming.order_by("starts").values_list("pk", flat=True).first()


def open_link(request, secret):
    """
    Trades the secret for a place in the session, so that it's only in one address. It can be used
    again until it ends: programs that check emails open links before people do.
    """
    link = PrivateLink.objects.filter(
        digest=PrivateLink.fingerprint(secret), booking__in=bookings(request)
    ).first()
    if link is None:
        log.info("Somebody opened a link that we don't know.")
        return None
    if not PrivateLink.objects.valid().filter(pk=link.pk).exists():
        if not too_many(request, "refused"):
            record(What.REFUSED, link.booking, link=link)
        return None
    request.session.cycle_key()
    others = [pk for pk in request.session.get(LINKS, []) if pk != link.pk]
    request.session[LINKS] = [*others, link.pk][-MOST_LINKS:]
    record(What.OPENED, link.booking, link=link)
    return link.booking


def note_visit(request, visit):
    """Once for each account, booking and session, and not each time that a page looks for changes."""
    seen = request.session.get("bookings_seen", [])
    if visit.user and visit.booking.pk not in seen:
        request.session["bookings_seen"] = [*seen, visit.booking.pk][-100:]
        record(What.OPENED, visit.booking, user=visit.user)


@transaction.atomic
def stop_links(booking, user=None):
    """Also the address from before there were links, which has no end of its own."""
    # First the booking, as everybody does, so that this waits for a change that's going on.
    fresh = Booking.objects.select_for_update().get(pk=booking.pk)
    fresh.links.revoke()
    fresh.code = Booking._meta.get_field("code").get_default()
    Booking.objects.filter(pk=fresh.pk).update(code=fresh.code)
    record(What.REVOKED, fresh, user=user)


def record(what, booking, user=None, link=None):
    AccessEntry.objects.create(what=what, booking=booking, user=user, link=link)


def can_ask(request, email):
    """Those that this address gets a new link for. Not again right after the last one."""
    lately = timezone.now() - timedelta(minutes=5)
    sent = PrivateLink.objects.filter(booking=OuterRef("pk"), created__gt=lately, revoked=None)
    coming = bookings(request).filter(
        ~Exists(sent), email__iexact=email, status=Booking.Status.BOOKED, ends__gt=timezone.now()
    )
    return coming.order_by("starts")[:5]
