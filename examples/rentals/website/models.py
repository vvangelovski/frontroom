from django.db import models
from wagtail import blocks
from wagtail.admin.panels import FieldPanel
from wagtail.fields import StreamField
from wagtail.images.blocks import ImageBlock
from wagtail.models import Page

from frontroom.datablocks import DataPageMixin

from .blocks import HomesBlock


class ContentPage(DataPageMixin, Page):
    intro = models.CharField(max_length=250, blank=True)
    body = StreamField(
        [
            ("text", blocks.RichTextBlock()),
            ("picture", ImageBlock()),
            ("homes", HomesBlock()),
        ],
        blank=True,
    )

    content_panels = [*Page.content_panels, FieldPanel("intro"), FieldPanel("body")]
    template = "frontroom/page.html"
