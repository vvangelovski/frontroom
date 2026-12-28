"""
Everything that happens during service. The website, the screens for staff and Backroom all come
through here, so the rules are in one place.

Whatever changes an order, a visit or a call locks the restaurant first. That's one lock, always the
same one, so nobody waits for each other in a circle, and two restaurants never wait for each other.
"""

from datetime import timedelta

from django.contrib.admin.models import CHANGE, LogEntry
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from .models import BasketLine, Branch, Call, Dish, MenuItem, Order, OrderLine, Sitting, Table

MOST_OF_ONE = 20
MOST_IN_ORDER = 60
MOST_WAITING_AT_TABLE = 8
MOST_WAITING_FOR_PICKUP = 3

Status = Order.Status
# From where an order can go where, and the permission that takes.
MOVES = {
    Status.COOKING: ([Status.NEW], "dining.cook_order"),
    Status.READY: ([Status.COOKING], "dining.cook_order"),
    Status.DONE: ([Status.READY], "dining.serve_table"),
    Status.CANCELLED: ([Status.NEW, Status.COOKING, Status.READY], "dining.cancel_order"),
}


class Problem(Exception):
    """Something that can't be done now, in words for the person who tried."""


def lock(branch_id):
    return Branch.objects.select_for_update().get(pk=branch_id)


def log(user, obj, text):
    LogEntry.objects.log_actions(user.pk, [obj], CHANGE, text, single_object=True)


# What guests do


def open_sitting(table):
    return table.sittings.filter(closed=None).first()


def basket(owner, place, branch):
    """Its lines with their price here. Sold-out dishes have ``can_order`` False."""
    if not owner:
        return []
    lines = list(BasketLine.objects.filter(owner=owner, place=place, item__branch=branch))
    items = MenuItem.objects.public().in_bulk([line.item_id for line in lines])
    found = []
    for line in lines:
        if item := items.get(line.item_id):
            line.item = item
            line.can_order = not item.is_sold_out
            line.total = item.price_here * line.quantity
            found.append(line)
    return found


@transaction.atomic
def change_basket(owner, place, item, by):
    """Adds ``by`` of a dish, or takes them away."""
    # The dish is what two quick taps have in common before there's a line.
    MenuItem.objects.select_for_update().get(pk=item.pk)
    if by > 0 and item.is_sold_out:
        raise Problem(f"{item.dish} has just sold out.")
    line, _ = BasketLine.objects.get_or_create(owner=owner, place=place, item=item)
    quantity = min(max(line.quantity + by, 0), MOST_OF_ONE)
    if quantity:
        BasketLine.objects.filter(pk=line.pk).update(quantity=quantity)
    else:
        line.delete()


@transaction.atomic
def place_order(branch, owner, place, *, sitting=None, name="", phone="", pickup_at=None):
    """Turns a basket into an order. The basket is gone after that, so sending twice is harmless."""
    branch = lock(branch.pk)
    now = timezone.now()
    waiting = Order.objects.filter(branch=branch).at_work()
    if sitting:
        if not Sitting.objects.filter(pk=sitting.pk, closed=None).exists():
            raise Problem("Your table has been closed. Please ask us to open it again.")
        if waiting.filter(sitting=sitting).count() >= MOST_WAITING_AT_TABLE:
            raise Problem(
                "The kitchen has a lot of orders from your table. Wait until some are ready."
            )
        start_by = now
    else:
        if not branch.takes_pickup_now(now):
            raise Problem(f"{branch} doesn’t take pickup orders at the moment.")
        if waiting.filter(owner=owner, sitting=None).count() >= MOST_WAITING_FOR_PICKUP:
            raise Problem("We’re still cooking your earlier orders. For more, please phone us.")
        cooking = timedelta(minutes=branch.pickup_minutes)
        pickup_at = max(pickup_at or now, now + cooking)
        start_by = pickup_at - cooking

    lines = basket(owner, place, branch)
    # Again, and now nobody can mark one as sold out until this is through.
    sold_out = set(
        MenuItem.objects.select_for_update()
        .filter(pk__in=[line.item_id for line in lines])
        .order_by("pk")
        .values_list("pk", "is_sold_out")
    )
    gone = [line for line in lines if (line.item_id, True) in sold_out]
    if gone:
        names = ", ".join(str(line.item.dish) for line in gone)
        raise Problem(f"Just sold out: {names}. Take it off your order, and send the rest.")
    if not lines:
        raise Problem("There’s nothing in your order yet.")
    if sum(line.quantity for line in lines) > MOST_IN_ORDER:
        raise Problem(
            f"That’s more than {MOST_IN_ORDER} things. Please talk to us for a big order."
        )

    day = timezone.localdate(now)
    last = Order.objects.filter(branch=branch, day=day).aggregate(Max("number"))["number__max"]
    order = Order.objects.create(
        branch=branch,
        sitting=sitting,
        day=day,
        number=(last or 0) + 1,
        name=name,
        phone=phone,
        pickup_at=pickup_at,
        owner=owner,
        created=now,
        start_by=start_by,
    )
    OrderLine.objects.bulk_create(
        OrderLine(
            order=order,
            dish=line.item.dish,
            name=line.item.dish.name,
            price=line.item.price_here,
            quantity=line.quantity,
            remark=line.remark,
        )
        for line in lines
    )
    BasketLine.objects.filter(pk__in=[line.pk for line in lines]).delete()
    BasketLine.objects.filter(created__lt=now - timedelta(days=1)).delete()
    return order


@transaction.atomic
def call(table, kind):
    lock(table.branch_id)
    sitting = open_sitting(table)
    if not sitting:
        raise Problem("Your table isn’t open yet. Please wave to us.")
    return Call.objects.get_or_create(sitting=sitting, kind=kind, answered=None)[0]


# What staff do. The screens and Backroom check who may work in which restaurant.


@transaction.atomic
def move_order(order, status, user):
    """Moves it on, once. The second of two people who press is told that it's done."""
    came_from, permission = MOVES[status]
    if not user.has_perm(permission):
        raise Problem("You can’t do that with your account.")
    lock(order.branch_id)
    now = timezone.now()
    changes = {"status": status}
    if status == Status.READY:
        changes["ready"] = now
    if status == Status.DONE:
        changes["done"] = now
    if not Order.objects.filter(pk=order.pk, status__in=came_from).update(**changes):
        order.refresh_from_db()
        raise Problem(f"Order {order.number} is {order.get_status_display().lower()} already.")
    order.refresh_from_db()
    log(user, order, f"{order.get_status_display()}.")


def may_serve(user):
    if not user.has_perm("dining.serve_table"):
        raise Problem("You can’t do that with your account.")


@transaction.atomic
def open_table(table, user):
    may_serve(user)
    lock(table.branch_id)
    sitting, is_new = Sitting.objects.get_or_create(
        table=table, closed=None, defaults={"opened_by": user}
    )
    if not is_new:
        raise Problem(f"{table.label} is open already.")
    return sitting


@transaction.atomic
def close_table(table, user):
    may_serve(user)
    lock(table.branch_id)
    sitting = open_sitting(table)
    if not sitting:
        raise Problem(f"{table.label} is closed already.")
    unserved = sitting.orders.exclude(status__in=[Status.DONE, Status.CANCELLED])
    if numbers := sorted(unserved.values_list("number", flat=True)):
        raise Problem(
            f"{table.label} still waits for order {', '.join(map(str, numbers))}. "
            "Serve or cancel that first."
        )
    now = timezone.now()
    sitting.closed, sitting.closed_by = now, user
    sitting.save(update_fields=["closed", "closed_by"])
    sitting.calls.filter(answered=None).update(answered=now, answered_by=user)
    BasketLine.objects.filter(place=table.code).delete()
    return sitting


@transaction.atomic
def answer_call(found, user):
    may_serve(user)
    lock(found.sitting.table.branch_id)
    if not Call.objects.filter(pk=found.pk, answered=None).update(
        answered=timezone.now(), answered_by=user
    ):
        raise Problem("Somebody is on the way already.")


@transaction.atomic
def set_sold_out(item, is_sold_out, user):
    if not user.has_perm("dining.sell_out_menuitem"):
        raise Problem("You can’t do that with your account.")
    if (
        MenuItem.objects.filter(pk=item.pk)
        .exclude(is_sold_out=is_sold_out)
        .update(is_sold_out=is_sold_out)
    ):
        log(user, item, "Sold out." if is_sold_out else "Back on the menu.")


def new_code(table):
    """The old QR code stops working."""
    table.code = Table._meta.get_field("code").get_default()
    table.save(update_fields=["code"])


def bill(sitting):
    """What a visit costs so far."""
    return Sitting.objects.with_bill().get(pk=sitting.pk).bill


def missing_dishes(branch):
    return Dish.objects.filter(is_listed=True).exclude(places__branch=branch)


@transaction.atomic
def fill_menu(branch):
    """Every dish of the chain that this restaurant doesn't have yet. Returns how many."""
    lock(branch.pk)
    new = [MenuItem(branch=branch, dish=dish) for dish in missing_dishes(branch)]
    return len(MenuItem.objects.bulk_create(new))
