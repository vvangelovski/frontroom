from wagtail import blocks

from talks.blocks import TalksBlock


class ColumnBlock(blocks.StreamBlock):
    heading = blocks.CharBlock()
    text = blocks.RichTextBlock()
    talks = TalksBlock()


class ColumnsBlock(blocks.StructBlock):
    """The layout that this site has had for years."""

    left = ColumnBlock(required=False)
    right = ColumnBlock(required=False)

    class Meta:
        template = "home/blocks/columns.html"
