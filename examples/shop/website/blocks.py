from wagtail import blocks

from frontroom.datablocks import DataBlock
from shop.models import Batch, Product, Zone
from shop.stock import offers


class ShelfBlock(DataBlock):
    """Every product as a bottle, as full as its batch."""

    def get_records(self, value, request):
        return list(offers(Product.objects.public()).items())

    class Meta:
        icon = "table"
        label = "The shelf"
        description = "Every sauce as a bottle that’s as full as its batch. Follows the orders."
        template = "website/blocks/shelf.html"
        live = 20


class NextBlock(DataBlock):
    heading = blocks.CharBlock(default="What we make next", max_length=100)

    def get_records(self, value, request):
        batches = Batch.objects.on_offer().filter(status="planned", product__is_listed=True)
        return batches.select_related("product").order_by("due", "number")

    class Meta:
        icon = "calendar-alt"
        label = "Next batches"
        description = "The batches that are planned and announced, with their dates."
        template = "website/blocks/next.html"


class ShippingBlock(DataBlock):
    heading = blocks.CharBlock(default="What shipping costs", max_length=100)

    def get_records(self, value, request):
        return Zone.objects.prefetch_related("countries", "rates")

    class Meta:
        icon = "globe"
        label = "Shipping prices"
        description = "Where we send, how long it takes and what it costs."
        template = "website/blocks/shipping.html"
