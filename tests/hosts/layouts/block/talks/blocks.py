from django.core.paginator import Paginator
from django.db.models import Count, F, IntegerField
from wagtail import blocks

from frontroom.datablocks import DataBlock

from .forms import PublicBookingForm, TalkFilter
from .models import Talk


class TalksBlock(DataBlock):
    """A search, pages as long as the editor wants, and seats that stay up to date."""

    heading = blocks.CharBlock(default="Talks")
    on_a_page = blocks.IntegerBlock(default=3, min_value=1, max_value=50)

    def get_records(self, value, request):
        """Also those that are full, or one that somebody has chosen would be gone from the form."""
        left = F("seats") - Count("bookings", output_field=IntegerField())
        # Two talks can have the same title. Without "pk", one could be on two pages.
        return Talk.objects.filter(is_public=True).annotate(left=left).order_by("title", "pk")

    def filter_records(self, records, filters):
        return records.filter(title__icontains=filters["q"])

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        # Empty for a search that isn't valid, such as ?page=x.
        wanted = getattr(context["filters"], "cleaned_data", {}).get("page")
        # The last one for a number that's too high, such as in an old link.
        context["records"] = Paginator(context["records"], value["on_a_page"]).get_page(wanted)
        return context

    class Meta:
        template = "talks/blocks/talks.html"
        filter_class = TalkFilter
        form_class = PublicBookingForm
        live = 20
