from wagtail import blocks
from wagtail.admin.panels import FieldPanel
from wagtail.fields import StreamField
from wagtail.models import Page

from frontroom.datablocks import DataPageMixin
from talks.blocks import TalksBlock

from .blocks import ColumnsBlock


class HomePage(DataPageMixin, Page):
    body = StreamField(
        [
            ("heading", blocks.CharBlock()),
            ("text", blocks.RichTextBlock()),
            ("columns", ColumnsBlock()),
            ("talks", TalksBlock()),
        ],
        blank=True,
    )

    content_panels = [*Page.content_panels, FieldPanel("body")]
