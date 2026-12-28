from datetime import timedelta

from django.utils import timezone
from wagtail import blocks

from dining.models import Branch, Dish, Order
from frontroom.datablocks import DataBlock
from frontroom.private import PrivateDataBlock

MOST_ON_PAGE = 6


def with_hours(branches):
    found = list(branches.prefetch_related("hours"))
    for branch in found:
        branch.closes = branch.closes_at()
    return found


class BranchesBlock(DataBlock):
    heading = blocks.CharBlock(default="Our restaurants", max_length=100)

    def get_records(self, value, request):
        return with_hours(Branch.objects.public()[:MOST_ON_PAGE])

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        count = Branch.objects.public().count()
        context["count"] = count if count > MOST_ON_PAGE else None
        return context

    class Meta:
        icon = "site"
        label = "Restaurants"
        description = (
            "The restaurants, with hours and a link to each menu. The first six, if there are more."
        )
        template = "website/blocks/branches.html"


class FavouritesBlock(DataBlock):
    heading = blocks.CharBlock(default="What people come back for", max_length=100)

    def get_records(self, value, request):
        # Only what's on the menu somewhere that guests can go.
        return (
            Dish.objects.filter(
                is_listed=True, is_favourite=True, places__branch__in=Branch.objects.public()
            )
            .select_related("section")
            .distinct()
        )

    class Meta:
        icon = "pick"
        label = "Favourite dishes"
        description = "The dishes marked as favourite in Backroom."
        template = "website/blocks/favourites.html"


def shown(order):
    """
    All that a guest sees of an order, for its own page and for the block. Named one by one, without
    the name and phone number: whoever has the address of that page can see it.
    """
    return {
        "number": order.number,
        "url": order.get_absolute_url(),
        "status": order.status,
        "guest_status": order.guest_status,
        "is_at_table": bool(order.sitting_id),
        "pickup_at": order.pickup_at,
        "branch": order.branch.name,
        "lines": [
            {"text": str(line), "remark": line.remark, "total": line.total}
            for line in order.lines.all()
        ],
        "total": order.total,
    }


class OrdersBlock(PrivateDataBlock):
    """What this browser has ordered since yesterday. It needs no account, as anywhere here."""

    heading = blocks.CharBlock(default="Your orders", max_length=100)
    nothing = blocks.TextBlock(
        default="Nothing in the last day. An order that you send from this phone shows here.",
        max_length=300,
        label="Text without orders",
    )

    def get_own(self, value, request):
        # The same mark as for the basket. See guest() in views.py.
        owner = request.session.get("guest", "")
        if not owner:
            return []
        since = timezone.now() - timedelta(days=1)
        found = Order.objects.filter(owner=owner, created__gt=since).with_total()
        found = found.select_related("branch").prefetch_related("lines").order_by("-created")
        return [shown(order) for order in found[:10]]

    def get_sample(self, value):
        line = {"text": "2 × Coffee", "remark": "", "total": 3}
        order = {"number": 12, "url": "#", "status": "cooking", "guest_status": "Being cooked"}
        return [{**order, "branch": "One of our restaurants", "lines": [line], "total": 3}]

    class Meta:
        icon = "list-ul"
        label = "Own orders"
        description = "What this guest has ordered in the last day, and how far it is."
        template = "website/blocks/orders.html"
        live = 4
