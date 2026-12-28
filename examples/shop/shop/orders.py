"""
What can happen to an order and a batch. The website, Backroom and the payments all do it with these.

Whoever sells or changes the bottles of a batch locks its row first. An order comes before its batches,
and batches in the order of their numbers, so that two people never wait for each other.
"""

from functools import partial

from django.db import transaction
from django.utils import timezone

from . import letters, payments
from .models import Batch, Order, OrderLine, Refund
from .stock import quote

Status = Order.Status


class Changed(Exception):
    """It isn't what the customer saw any more."""


class NotNow(Exception):
    """It can't be done, or not any more. The message is for the person who tried."""


def lock(**which):
    """The batches, with ``taken`` counted after everybody else is done with them."""
    numbers = Batch.objects.filter(**which).order_by("pk").values_list("pk", flat=True)
    list(Batch.objects.select_for_update().filter(pk__in=list(numbers)).order_by("pk"))
    return Batch.objects.filter(pk__in=list(numbers)).select_related("product").with_taken()


@transaction.atomic
def place(basket, seen, country=None, is_pickup=False, **details):
    """Makes the order and holds its bottles until it's paid, or raises ``Changed``."""
    lock(product__in={entry["product"] for entry in basket})
    found = quote(basket, country, is_pickup)
    if not found.can_order or found.seen != seen:
        raise Changed
    order = Order.objects.create(
        country=found.country,
        is_pickup=is_pickup,
        shipping=found.shipping,
        total=found.total,
        held_until=timezone.now() + payments.HOLD,
        **details,
    )
    OrderLine.objects.bulk_create(
        OrderLine(
            order=order,
            product=item.product,
            batch=batch,
            quantity=some,
            price=item.product.price,
            text=item.text,
        )
        for item in found.items
        for batch, some in item.pieces
    )
    return order


def find(order):
    """As it is now, and nobody else can change it until we're done."""
    return Order.objects.select_for_update().get(pk=order.pk)


def still_there(order):
    """Whether its bottles can be sold to it, also when it was late and somebody else may have them."""
    needs = {}
    for line in order.lines.all():
        needs[line.batch_id] = needs.get(line.batch_id, 0) + line.quantity
    counts = 0 if order.is_held else 1
    return all(
        batch.status != Batch.Status.PULLED
        and batch.for_sale - batch.taken >= needs[batch.pk] * counts
        for batch in lock(pk__in=needs)
    )


@transaction.atomic
def pay(order, payment):
    """
    Somebody says that it's paid: the customer's browser, a message from Stripe, or our own look. That can
    happen twice, late, and at the same moment.
    """
    order = find(order)
    if order.payment:
        if order.payment != payment and not order.refunds.filter(payment=payment).exists():
            give_back(order, "Paid twice", payment)
        return order
    order.payment, order.paid = payment, timezone.now()
    if still_there(order):
        order.status = Status.PAID
        letters.send_after(order, "paid")
    else:
        order.status = Status.CANCELLED
        give_back(order, "Paid too late")
        letters.send_after(order, "too_late")
    order.save()
    return order


def give_back(order, reason, payment=None):
    """Writes down that we owe it. The money itself goes back after everything is stored."""
    if not order.total:
        return
    refund = Refund.objects.create(
        order=order, payment=payment or order.payment, amount=order.total, reason=reason
    )
    transaction.on_commit(partial(payments.try_to_refund, refund))


@transaction.atomic
def cancel(order, by_customer=False):
    """The bottles are free again. Customers can do it as long as they wait for a batch."""
    order = find(order)
    if order.status != Status.PAID or (by_customer and not order.planned):
        raise NotNow("This order can’t be cancelled any more.")
    order.status = Status.CANCELLED
    order.owes_news = False
    order.save()
    give_back(order, "Cancelled by the customer" if by_customer else "Cancelled")
    letters.send_after(order, "cancelled")
    return order


@transaction.atomic
def send(order, tracking=""):
    order = find(order)
    if order.status != Status.PAID:
        raise NotNow("Somebody was faster: it isn’t waiting any more.")
    # So that nobody pulls a batch at the same moment.
    lock(pk__in=order.lines.values("batch"))
    if order.is_pulled:
        raise NotNow("It has bottles from a batch that was pulled. Cancel it instead.")
    if order.planned:
        raise NotNow(f"{order.planned} isn’t bottled yet.")
    order.status, order.sent, order.tracking = Status.SENT, timezone.now(), tracking
    order.save()
    letters.send_after(order, "sent")
    return order


@transaction.atomic
def refund(order):
    """After sending. The bottles don't come back."""
    order = find(order)
    if order.status != Status.SENT:
        raise NotNow("Only an order that was sent can be refunded like this.")
    order.status = Status.REFUNDED
    order.save()
    give_back(order, "Refunded after sending")
    letters.send_after(order, "refunded")
    return order


def give_up(order):
    """
    The customer wants to change something before paying. If they have paid after all, in another tab, the
    order is kept.
    """
    if payment := payments.close(order):
        return pay(order, payment)
    return expire(order)


@transaction.atomic
def expire(order):
    order = find(order)
    if order.status == Status.NEW:
        order.status = Status.EXPIRED
        order.save()
    return order


# Batches


@transaction.atomic
def put_on_sale(batch):
    """From now on, people buy what's there."""
    batch = lock(pk=batch.pk).get()
    if batch.status != Batch.Status.PLANNED:
        raise NotNow("It’s on sale already, or it was pulled.")
    if not batch.made or not batch.best_before:
        raise NotNow("First fill in how many bottles there are and the best before date, and save.")
    batch.status = Batch.Status.ON_SALE
    if (short := batch.taken - batch.for_sale) > 0:
        raise NotNow(
            f"{batch.taken} bottles were ordered in advance, {short} more than there are. "
            "Cancel some of those orders first, the latest ones for example."
        )
    batch.due = min(batch.due, timezone.localdate())
    batch.printed = batch.product.label()
    batch.save()
    return batch


@transaction.atomic
def pull(batch):
    """Nobody can buy it any more, and nothing of it can be sent."""
    batch = lock(pk=batch.pk).get()
    if batch.status != Batch.Status.ON_SALE:
        raise NotNow("Only a batch that’s on sale can be pulled.")
    batch.status = Batch.Status.PULLED
    batch.save()
    return batch
