from wagtail import blocks


class ColumnBlock(blocks.StreamBlock):
    heading = blocks.CharBlock()
    text = blocks.RichTextBlock()


class ColumnsBlock(blocks.StructBlock):
    """The layout that this site has had for years."""

    left = ColumnBlock(required=False)
    right = ColumnBlock(required=False)

    class Meta:
        template = "home/blocks/columns.html"
