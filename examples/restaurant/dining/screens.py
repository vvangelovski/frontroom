"""The screens for staff: the kitchen, the floor, and the QR cards to print."""

import segno
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from live.pages import live_page

from . import service
from .models import Branch, Call, MenuItem, Order, Sitting, Table

Status = Order.Status
staff_only = login_required(login_url="wagtailadmin_login")
SCREENS = [("kitchen", "Kitchen", "dining.cook_order"), ("floor", "Tables", "dining.serve_table")]


def screens_for(user):
    """What somebody can open: [(restaurant, [(label, address), ...]), ...]."""
    names = [(name, label) for name, label, permission in SCREENS if user.has_perm(permission)]
    if not names:
        return []
    return [
        (branch, [(label, reverse(name, args=[branch.slug])) for name, label in names])
        for branch in Branch.objects.for_staff(user).public()
    ]


def get_branch(request, slug, permission=None):
    """Of the places where this person works. Any other doesn't exist for them."""
    branch = get_object_or_404(Branch.objects.for_staff(request.user), slug=slug)
    if permission and not request.user.has_perm(permission):
        raise PermissionDenied
    return branch


@staff_only
@never_cache
def choose(request):
    found = screens_for(request.user)
    if not found:
        raise PermissionDenied
    if len(found) == 1 and len(found[0][1]) == 1:
        return redirect(found[0][1][0][1])
    return render(request, "dining/choose.html", {"title": "Kitchen and tables", "screens": found})


@staff_only
@never_cache
def choose_cards(request):
    """Also those that aren't on the website yet: the cards have to be there on the first day."""
    if not request.user.has_perm("dining.serve_table"):
        raise PermissionDenied
    found = [
        (branch, [("QR cards", reverse("cards", args=[branch.slug]))])
        for branch in Branch.objects.for_staff(request.user)
    ]
    if len(found) == 1:
        return redirect(found[0][1][0][1])
    return render(request, "dining/choose.html", {"title": "QR cards", "screens": found})


@staff_only
def kitchen(request, slug):
    branch = get_branch(request, slug, "dining.cook_order")
    orders = Order.objects.filter(branch=branch).at_work().order_by("start_by", "pk")
    items = MenuItem.objects.public().filter(branch=branch)

    def get_context():
        found = list(orders.select_related("sitting__table").prefetch_related("lines"))
        return {
            "branch": branch,
            "waiting": [order for order in found if order.status == Status.NEW],
            "cooking": [order for order in found if order.status == Status.COOKING],
            "items": items,
            "sold_out": [item for item in items if item.is_sold_out],
            "now": timezone.now(),
        }

    depends_on = [
        list(orders.values_list("pk", "status")),
        list(items.values_list("pk", "is_sold_out", "dish__name")),
    ]
    return live_page(request, "dining/kitchen.html", depends_on, get_context)


@staff_only
def floor(request, slug):
    branch = get_branch(request, slug, "dining.serve_table")
    tables = Table.objects.filter(branch=branch)
    calls = Call.objects.filter(sitting__table__branch=branch, answered=None)
    open_now = Sitting.objects.filter(table__branch=branch, closed=None)
    orders = Order.objects.filter(
        branch=branch, status__in=[Status.NEW, Status.COOKING, Status.READY]
    ).order_by("ready", "start_by")

    def get_context():
        visits = {visit.table_id: visit for visit in open_now.with_bill()}
        found = list(orders.select_related("sitting__table").prefetch_related("lines").with_total())
        rows = []
        # So that 10 comes after 9.
        for table in sorted(tables, key=lambda t: (len(t.name), t.name)):
            visit = visits.get(table.pk)
            rows.append(
                {
                    "table": table,
                    "visit": visit,
                    "bill": visit.bill if visit else 0,
                    "waiting": [o for o in found if visit and o.sitting_id == visit.pk],
                }
            )
        return {
            "branch": branch,
            "calls": calls.select_related("sitting__table"),
            "ready": [order for order in found if order.status == Status.READY],
            "pickups": [o for o in found if not o.sitting_id and o.status != Status.READY],
            "rows": rows,
        }

    depends_on = [
        list(tables.values_list("pk", "name")),
        list(calls.values_list("pk")),
        list(open_now.values_list("pk")),
        list(orders.values_list("pk", "status")),
        # Orders that are done count for the bill.
        list(Order.objects.filter(sitting__in=open_now).values_list("pk", "status")),
    ]
    return live_page(request, "dining/floor.html", depends_on, get_context)


@staff_only
@require_POST
def do(request, slug):
    """Every button of both screens. What it's about has to be in this restaurant."""
    branch = get_branch(request, slug)
    user = request.user
    kinds = {
        "order": Order.objects.filter(branch=branch),
        "table": Table.objects.filter(branch=branch),
        "call": Call.objects.filter(sitting__table__branch=branch),
        "item": MenuItem.objects.filter(branch=branch),
    }
    steps = {
        "start": ("order", lambda order: service.move_order(order, Status.COOKING, user)),
        "ready": ("order", lambda order: service.move_order(order, Status.READY, user)),
        "done": ("order", lambda order: service.move_order(order, Status.DONE, user)),
        "open": ("table", lambda table: service.open_table(table, user)),
        "close": ("table", lambda table: service.close_table(table, user)),
        "answer": ("call", lambda call: service.answer_call(call, user)),
        "sell_out": ("item", lambda item: service.set_sold_out(item, True, user)),
        "bring_back": ("item", lambda item: service.set_sold_out(item, False, user)),
    }
    name, _, number = request.POST.get("do", "").partition(":")
    if name not in steps or not number.isdecimal() or len(number) > 18:
        raise Http404
    kind, step = steps[name]
    found = get_object_or_404(kinds[kind], pk=number)
    try:
        step(found)
    except service.Problem as problem:
        messages.error(request, str(problem))
    back = "floor" if request.POST.get("back") == "floor" else "kitchen"
    return redirect(back, branch.slug)


@staff_only
@never_cache
def cards(request, slug):
    branch = get_branch(request, slug, "dining.serve_table")
    found = []
    for table in sorted(branch.tables.all(), key=lambda t: (len(t.name), t.name)):
        address = request.build_absolute_uri(table.get_absolute_url())
        code = segno.make(address, error="m", micro=False)
        # segno makes this SVG from the address alone.
        picture = mark_safe(code.svg_inline(omitsize=True, border=4))  # noqa: S308
        found.append({"table": table, "address": address, "picture": picture})
    context = {"branch": branch, "cards": found, "host": request.get_host()}
    return render(request, "dining/cards.html", context)
