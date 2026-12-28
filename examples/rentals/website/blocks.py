from django.db.models import Q
from django.utils import timezone
from wagtail import blocks

from frontroom.datablocks import DataBlock
from homes.models import Booking, Home

from .forms import StayFilter


def listed_homes():
    """What the world may see. Its owner, contract and lock never are, on any page."""
    return Home.objects.filter(is_listed=True, listed_from__lte=timezone.localdate())


class HomesBlock(DataBlock):
    heading = blocks.CharBlock(default="Our homes", max_length=100)

    def get_records(self, value, request):
        return listed_homes()

    def filter_records(self, records, filters):
        arrival, departure = filters["arrival"], filters["departure"]
        if filters["people"]:
            records = records.filter(sleeps__gte=filters["people"])
        if arrival and departure:
            taken = Booking.objects.filter(arrival__lt=departure, departure__gt=arrival).exclude(
                status=Booking.Status.CANCELLED
            )
            records = records.filter(
                ~Q(pk__in=taken.values("home")),
                minimum_nights__lte=(departure - arrival).days,
            )
        return records

    class Meta:
        icon = "home"
        label = "Homes"
        description = "Every listed home, with a search for free nights."
        template = "website/blocks/homes.html"
        filter_class = StayFilter
