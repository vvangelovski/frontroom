"""What can happen to a booking. The website and Backroom both do it with these."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from . import letters
from .models import Booking, Taken
from .times import able, offered

CHANGES = timedelta(hours=3)  # Online, not later than this before the start.
REMIND = timedelta(hours=24)


class TooLate(Exception):
    """It can't be changed any more, or not by the customer."""


class Changed(TooLate):
    """It isn't what the customer was looking at any more."""


class NotTheirs(Exception):
    """The link was stopped, or the booking is somebody else's by now."""


def hold(booking, seen=None, may=None):
    """
    The booking as it is now, and nobody else can change it until we're done. ``may`` is asked about
    that one, because a link can be stopped between opening the page and pressing the button.
    """
    fresh = Booking.objects.select_for_update().get(pk=booking.pk)
    if may and not may(fresh):
        raise NotTheirs
    if not can_change(fresh):
        raise TooLate
    if seen is not None and seen != fresh.seen:
        raise Changed
    return fresh


def candidates(service, start, stylist=None, without=None):
    """Who can do it then, among those that strangers may book."""
    stylists = able(service)
    if stylist:
        stylists = stylists.filter(pk=stylist.pk)
    day = timezone.localdate(start)
    return offered(service, stylists, day, day, without).get(day, {}).get(start, [])


def needs_no_reminder(booking):
    """With less than a day to go, the message about the booking itself is enough."""
    if booking.starts - timezone.now() <= REMIND:
        booking.reminded_of = booking.starts


def book(service, start, stylist=None, **details):
    """
    For the website. Without a stylist, anyone who's free, and if somebody else was faster, the
    next one. Raises ``Taken`` if there's nobody.
    """
    for one in candidates(service, start, stylist):
        booking = Booking(service=service, stylist=one, starts=start, is_online=True, **details)
        needs_no_reminder(booking)
        try:
            with transaction.atomic():
                booking.save()
                letters.send_after(booking, "booked")
        except Taken:
            continue
        return booking
    raise Taken


def can_change(booking):
    """Whether the customer still can."""
    return booking.status == Booking.Status.BOOKED and booking.starts - timezone.now() >= CHANGES


def move(booking, start, stylist=None, seen=None, may=None, **details):
    """
    For the website. If it raises ``Taken``, the old time is still theirs. With ``seen``, only if the
    booking is still what they decided about.
    """
    for one in candidates(booking.service, start, stylist, booking):
        try:
            with transaction.atomic():
                # As it is now, because the salon may have cancelled it a moment ago.
                fresh = hold(booking, seen, may)
                for name, value in details.items():
                    setattr(fresh, name, value)
                fresh.stylist, fresh.starts = one, start
                fresh.reminded_of = None
                needs_no_reminder(fresh)
                fresh.save()
                letters.send_after(fresh, "moved")
        except Taken:
            continue
        return fresh
    raise Taken


@transaction.atomic
def cancel(booking, by_customer=False, seen=None, may=None):
    if by_customer:
        fresh = hold(booking, seen, may)
    else:
        fresh = Booking.objects.select_for_update().get(pk=booking.pk)
        if fresh.status != Booking.Status.BOOKED:
            raise TooLate
    fresh.status = Booking.Status.CANCELLED
    fresh.save()
    letters.send_after(fresh, "cancelled")
    return fresh


@transaction.atomic
def step(booking, status, only_from):
    """Moves it on, if it's still what the person saw. Raises ``Taken`` when put back too late."""
    fresh = Booking.objects.select_for_update().get(pk=booking.pk)
    if fresh.status not in only_from:
        raise TooLate
    fresh.status = status
    fresh.save()
    return fresh
