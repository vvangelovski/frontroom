from django.db import transaction

from .models import Booking, Talk


class TalkFull(Exception):
    pass


@transaction.atomic
def book(talk, name, email):
    """The only way to a seat, for the website and for anything else."""
    booking = Booking.objects.create(talk=talk, name=name, email=email)
    locked = Talk.objects.select_for_update().get(pk=talk.pk)
    if locked.bookings.count() > locked.seats:
        raise TalkFull  # Takes back the booking too.
    return booking
