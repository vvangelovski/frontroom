from django.http import HttpResponse
from wagtail import blocks
from wagtail.admin.panels import FieldPanel
from wagtail.fields import StreamField
from wagtail.models import Page

from frontroom.datablocks import DataPageMixin
from frontroom.private import PrivatePageMixin

from .blocks import (
    CoursesBlock,
    OwnPlacesBlock,
    PairBlock,
    ReceiptCoursesBlock,
    SeatsBlock,
    TwoColumnsBlock,
)

BLOCKS = [
    ("text", blocks.RichTextBlock()),
    ("courses", CoursesBlock()),
    ("receipt_courses", ReceiptCoursesBlock()),
    ("seats", SeatsBlock()),
    ("columns", TwoColumnsBlock()),
    ("pair", PairBlock()),
    ("list", blocks.ListBlock(CoursesBlock())),
]


class NewsletterPage(Page):
    """Has a form of its own, which has nothing to do with data blocks."""

    class Meta:
        abstract = True

    def serve(self, request, *args, **kwargs):
        if request.POST.get("newsletter"):
            return HttpResponse("Subscribed")
        return super().serve(request, *args, **kwargs)


class ContentPage(DataPageMixin, NewsletterPage):
    body = StreamField(BLOCKS, blank=True)
    aside = StreamField(BLOCKS, blank=True)

    content_panels = [*Page.content_panels, FieldPanel("body"), FieldPanel("aside")]
    template = "website/page.html"

    def accepts_block(self, placed, request):
        members_only = any(value.get("members_only") for value in placed.parents)
        return request.user.is_authenticated or not members_only


class SchoolPage(DataPageMixin, Page):
    """In a site with a look of its own, which doesn't use the base template of frontroom."""

    body = StreamField([("seats", SeatsBlock()), ("columns", TwoColumnsBlock())], blank=True)

    content_panels = [*Page.content_panels, FieldPanel("body")]
    template = "website/school_page.html"


class OwnPage(PrivatePageMixin, Page):
    body = StreamField(
        [
            ("text", blocks.RichTextBlock()),
            ("own_places", OwnPlacesBlock()),
            ("list", blocks.ListBlock(OwnPlacesBlock())),
        ],
        blank=True,
    )

    content_panels = [*Page.content_panels, FieldPanel("body")]
    template = "frontroom/page.html"
