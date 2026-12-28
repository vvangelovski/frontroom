from django.db.models import Q
from wagtail import blocks

from frontroom.datablocks import DataBlock
from places.models import Place

from .forms import PlaceFilter, PlaceForm


class PlacesBlock(DataBlock):
    heading = blocks.CharBlock(default="Places", max_length=100)
    show_map = blocks.BooleanBlock(required=False, default=True, label="With a map")

    def get_records(self, value, request):
        found = Place.objects.filter(status=Place.Status.PUBLISHED)
        return found.prefetch_related("kinds")

    def filter_records(self, records, filters):
        for word in filters["q"].split()[:8]:
            records = records.filter(
                Q(name__icontains=word)
                | Q(summary__icontains=word)
                | Q(street__icontains=word)
                | Q(area__icontains=word)
                | Q(pk__in=Place.objects.filter(kinds__name__icontains=word))
            )
        if filters["kind"]:
            records = records.filter(kinds=filters["kind"])
        return records

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        if value["show_map"]:
            context["places"] = [
                place.as_marker()
                for place in context["records"]
                if None not in (place.latitude, place.longitude)
            ]
        return context

    class Meta:
        icon = "site"
        label = "Places"
        description = "All published places, with a search and a map."
        template = "website/blocks/places.html"
        filter_class = PlaceFilter


class AddPlaceBlock(DataBlock):
    heading = blocks.CharBlock(default="Add a place", max_length=100)

    def get_records(self, value, request):
        return Place.objects.none()

    class Meta:
        icon = "form"
        label = "Form to add a place"
        description = "What people send waits under “Places” until an editor publishes it."
        template = "website/blocks/add_place.html"
        form_class = PlaceForm
