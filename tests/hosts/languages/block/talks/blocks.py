from wagtail import blocks

from frontroom.datablocks import DataBlock

from .forms import PublicBookingForm
from .models import Talk


class TalksBlock(DataBlock):
    """What's written around the talks is content, so whoever translates the page translates it too."""

    heading = blocks.CharBlock(default="Talks")
    button = blocks.CharBlock(default="Book")
    thanks = blocks.CharBlock(default="See you there.")

    def get_records(self, value, request):
        return Talk.objects.public()

    class Meta:
        template = "talks/blocks/talks.html"
        form_class = PublicBookingForm
