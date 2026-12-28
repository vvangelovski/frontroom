from backroom.dashboard import Number, Table
from django.db.models import Sum
from django.urls import reverse
from django.utils import timezone

from .models import Batch, Order, Refund

SHOWN = 12


def home(request):
    """What there is to do today. An open page keeps it up to date by itself."""
    if not request.user.has_perm("shop.view_order"):
        return []
    page = reverse("admin:shop_order_changelist")
    to_pack = Order.objects.to_pack()
    parts = [
        Number("To pack", to_pack.count(), url=f"{page}?do=pack"),
        Number("Wait for a batch", Order.objects.waiting().count(), url=f"{page}?do=wait"),
    ]
    if held_up := Order.objects.held_up().count():
        parts.append(Number("To cancel, batch pulled", held_up, url=f"{page}?do=cancel"))
    if owed := Refund.objects.filter(done=None).values("order").distinct().count():
        parts.append(Number("Refunds that failed", owed, url=f"{page}?do=refund"))
    if request.user.has_perm("shop.refund_order"):
        month = timezone.localtime().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        sold = Order.objects.filter(status__in=["paid", "sent"], paid__gte=month)
        sum_ = sold.aggregate(sum=Sum("total"))["sum"] or 0
        parts.append(Number(f"Sold in {month:%B}", f"€{sum_:,.0f}", note=f"{sold.count()} orders"))
    first = to_pack.order_by("paid").prefetch_related("lines__product")[:SHOWN]
    parts.append(
        Table(
            "To pack, oldest first",
            ["Order", "For", "In it"],
            [
                [
                    (order.number, reverse("admin:shop_order_change", args=[order.pk])),
                    order.name,
                    ", ".join(str(line) for line in order.lines.all()),
                ]
                for order in first
            ],
            empty="Everything is on its way.",
        )
    )
    if request.user.has_perm("shop.view_batch"):
        parts.append(batches())
    return parts


def batches():
    rows = []
    for batch in Batch.objects.exclude(status="pulled").select_related("product").with_taken():
        is_planned = batch.status == Batch.Status.PLANNED
        if not is_planned and not batch.left:
            continue
        rows.append(
            [
                (str(batch), reverse("admin:shop_batch_change", args=[batch.pk])),
                f"Planned for {batch.due.day} {batch.due:%B}" if is_planned else "On sale",
                f"{batch.taken} ordered"
                if is_planned
                else f"{batch.left} of {batch.for_sale} left",
            ]
        )
    return Table("Batches", ["Batch", "Now", "Bottles"], rows, empty="Nothing planned or on sale.")
