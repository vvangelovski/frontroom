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


def move(booking, start, stylist=None):
    """For the website. If it raises ``Taken``, the old time is still theirs."""
    for one in candidates(booking.service, start, stylist, booking):
        try:
            with transaction.atomic():
                # As it is now, because the salon may have cancelled it a moment ago.
                fresh = Booking.objects.select_for_update().get(pk=booking.pk)
                if not can_change(fresh):
                    raise TooLate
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
def cancel(booking, by_customer=False):
    fresh = Booking.objects.select_for_update().get(pk=booking.pk)
    if not (can_change(fresh) if by_customer else fresh.status == Booking.Status.BOOKED):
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
