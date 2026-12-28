from django import forms
from django.db.models import Count, F, IntegerField
from wagtail import blocks

from frontroom.datablocks import DataBlock

from .forms import PublicBookingForm
from .models import Talk


class TalkFilter(forms.Form):
    q = forms.CharField(required=False, label="Search")


class TalksBlock(DataBlock):
    heading = blocks.CharBlock(default="Talks")

    def get_records(self, value, request):
        left = F("seats") - Count("bookings", output_field=IntegerField())
        return Talk.objects.public(request).annotate(left=left).order_by("title", "pk")

    def filter_records(self, records, filters):
        return records.filter(title__icontains=filters["q"])

    class Meta:
        template = "talks/blocks/talks.html"
        filter_class = TalkFilter
        form_class = PublicBookingForm
        live = 20
