from backroom.dashboard import Number, Table
from django.db.models import Count
from django.urls import reverse
from django.utils.formats import date_format
from django.utils.timezone import localtime

from .models import Place


def home(request):
    if not request.user.has_perm("places.view_place"):
        return []
    page = reverse("admin:places_place_changelist")

    def link(place):
        return (place, reverse("admin:places_place_change", args=[place.pk]))

    if not request.user.has_perm("places.publish_place"):
        own = Place.objects.filter(owner=request.user)
        return [
            Table(
                "Your entries",
                ["Place", "Status"],
                [[link(place), place.get_status_display()] for place in own],
                empty="There’s nothing with your name on it yet. Write to the editors.",
            )
        ]
    waiting = Place.objects.filter(status="submitted").order_by("created")
    counted = dict(Place.objects.values_list("status").annotate(Count("pk")).order_by())
    return [
        Number("Waiting for review", len(waiting), url=f"{page}?status__exact=submitted"),
        Number("Published", counted.get("published", 0), url=f"{page}?status__exact=published"),
        Table(
            "To review",
            ["Place", "Street", "Since"],
            [
                [link(place), place.street, date_format(localtime(place.created))]
                for place in waiting[:10]
            ],
            empty="Nothing is waiting.",
        ),
    ]
