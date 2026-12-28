from django.db import models
from wagtail import blocks
from wagtail.admin.panels import FieldPanel
from wagtail.fields import StreamField
from wagtail.images.blocks import ImageBlock
from wagtail.models import Page

from frontroom.datablocks import DataPageMixin
from frontroom.private import PrivatePageMixin

from .blocks import BranchesBlock, FavouritesBlock, OrdersBlock


def make_body(*more):
    return StreamField(
        [
            ("text", blocks.RichTextBlock()),
            ("picture", ImageBlock()),
            ("branches", BranchesBlock()),
            ("favourites", FavouritesBlock()),
            *more,
        ],
        blank=True,
    )


class HomePage(DataPageMixin, Page):
    intro = models.CharField(max_length=250, blank=True)
    body = make_body()

    content_panels = [*Page.content_panels, FieldPanel("intro"), FieldPanel("body")]
    template = "website/home.html"
    max_count = 1


class ContentPage(PrivatePageMixin, Page):
    intro = models.CharField(max_length=250, blank=True)
    body = make_body(("orders", OrdersBlock()))

    content_panels = [*Page.content_panels, FieldPanel("intro"), FieldPanel("body")]
    template = "frontroom/page.html"
