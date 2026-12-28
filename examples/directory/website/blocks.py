from django.core.paginator import Paginator
from django.db.models import Q
from wagtail import blocks

from frontroom.datablocks import DataBlock
from places.models import Place

from .forms import PlaceFilter, PlaceForm

ON_A_PAGE = 25


def get_page(records, wanted):
    """
    As from ``Paginator``, with the last page for a number that's too high, such as in an old link. But a
    search that finds only a few is one query, not a second one to count them.
    """
    if (wanted or 1) > 1:
        return Paginator(records, ON_A_PAGE).get_page(wanted)
    first = list(records[: ON_A_PAGE + 1])
    if len(first) <= ON_A_PAGE:
        return Paginator(first, ON_A_PAGE).page(1)
    page = Paginator(records, ON_A_PAGE).page(1)
    page.object_list = first[:ON_A_PAGE]
    return page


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
        # Two places can have the same name. Without the second field they could change places
        # between one page and the next, and somebody would never see one of them.
        records = context["records"].order_by("name", "pk")
        wanted = getattr(context["filters"], "cleaned_data", {}).get("page")
        page = get_page(records, wanted)
        context["records"] = page
        context["numbers"] = list(
            page.paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1)
        )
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
