from django.db import models
from django.shortcuts import redirect
from django.utils.cache import add_never_cache_headers
from wagtail import blocks
from wagtail.admin.panels import FieldPanel
from wagtail.fields import StreamField
from wagtail.images.blocks import ImageBlock
from wagtail.models import Page, Site

from frontroom.private import PrivatePageMixin
from salon import access

from .blocks import (
    AppointmentBlock,
    AppointmentsBlock,
    FreeTimesBlock,
    ServicesBlock,
    StylistsBlock,
)


class ContentPage(PrivatePageMixin, Page):
    intro = models.CharField(max_length=250, blank=True)
    body = StreamField(
        [
            ("text", blocks.RichTextBlock()),
            ("picture", ImageBlock()),
            ("times", FreeTimesBlock()),
            ("services", ServicesBlock()),
            ("stylists", StylistsBlock()),
            ("appointment", AppointmentBlock()),
            ("appointments", AppointmentsBlock()),
        ],
        blank=True,
    )

    content_panels = [*Page.content_panels, FieldPanel("intro"), FieldPanel("body")]
    template = "website/page.html"

    def serve(self, request, *args, **kwargs):
        is_visit = request.method == "GET" and not getattr(request, "is_preview", False)
        is_open = is_visit and "booking" not in request.GET and self.has_appointment()
        if is_open and (number := access.first(request)):
            query = request.GET.copy()
            query["booking"] = number
            response = redirect(f"{request.path}?{query.urlencode()}")
            add_never_cache_headers(response)
            return response
        return super().serve(request, *args, **kwargs)

    def has_appointment(self):
        return any(isinstance(found.block, AppointmentBlock) for found in self.get_data_blocks())


def appointment_page(request):
    """Where editors have put the block for one booking on this website, or ``None``."""
    site = Site.find_for_request(request)
    pages = ContentPage.objects.live().in_site(site).order_by("path") if site else []
    return next((page for page in pages if page.has_appointment()), None)
