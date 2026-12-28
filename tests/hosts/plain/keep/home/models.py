from wagtail import blocks
from wagtail.admin.panels import FieldPanel
from wagtail.fields import StreamField
from wagtail.models import Page


class OldTalksBlock(blocks.StructBlock):
    """For what editors wrote while Frontroom was here, also in old versions."""

    heading = blocks.CharBlock()

    class Meta:
        template = "home/blocks/old_talks.html"
        label = "Talks (old)"


class HomePage(Page):
    body = StreamField(
        [
            ("heading", blocks.CharBlock()),
            ("text", blocks.RichTextBlock()),
            ("talks", OldTalksBlock()),
        ],
        blank=True,
    )

    content_panels = [*Page.content_panels, FieldPanel("body")]
