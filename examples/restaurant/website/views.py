from itertools import groupby

from django.contrib import messages
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.crypto import get_random_string
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from dining import service
from dining.models import BasketLine, Branch, Call, MenuItem, Order, Table
from frontroom.forms import too_many
from live.pages import live_page

from .blocks import shown, with_hours
from .forms import PickupForm

PICKUP = "pickup"


def guest(request, make=False):
    """Who this is, as far as we need to know: the same browser as before."""
    if make and "guest" not in request.session:
        request.session["guest"] = get_random_string(32)
    return request.session.get("guest", "")


class Place:
    """Where somebody orders from: a table, or a restaurant to pick up from."""

    def __init__(self, request, slug=None, code=None):
        self.table = self.sitting = None
        if code:
            tables = Table.objects.select_related("branch").filter(
                branch__in=Branch.objects.public()
            )
            self.table = get_object_or_404(tables, code=code)
            self.branch = self.table.branch
            self.sitting = service.open_sitting(self.table)
            self.key = self.table.code
            self.can_order = self.sitting is not None
            self.title = self.table.label
        else:
            self.branch = get_object_or_404(Branch.objects.public(), slug=slug)
            self.key = PICKUP
            self.can_order = self.branch.takes_pickup_now()
            self.title = str(self.branch)
        self.url = (self.table or self.branch).get_absolute_url()
        self.basket_url = f"{self.url}basket/"
        self.order_url = f"{self.url}order/"
        self.call_url = f"{self.url}call/"

    def basket(self, request):
        return service.basket(guest(request), self.key, self.branch)

    def orders(self, request):
        """Those of the whole table, or this browser's own for pickup that aren't done."""
        found = Order.objects.filter(branch=self.branch)
        if self.table:
            found = found.filter(sitting=self.sitting) if self.sitting else found.none()
        else:
            owner = guest(request)
            waiting = ["new", "cooking", "ready"]
            found = (
                found.filter(owner=owner, sitting=None, status__in=waiting)
                if owner
                else found.none()
            )
        return found.order_by("created")


def restaurants(request):
    """All of them, with a search once there are more than fit on a screen or two."""
    everywhere = Branch.objects.public()
    found = everywhere
    words = request.GET.get("q", "").replace("\0", "")[:100]
    for word in words.split()[:8]:
        found = found.filter(Q(name__icontains=word) | Q(address__icontains=word))
    context = {
        "records": with_hours(found),
        "words": words,
        "can_search": everywhere.count() > 6,
    }
    return render(request, "website/restaurants.html", context)


def add_up(lines):
    able = [line for line in lines if line.can_order]
    return {
        "count": sum(line.quantity for line in able),
        "sum": sum(line.total for line in able),
    }


def menu(request, slug=None, code=None):
    """The menu of a restaurant, for a table or for pickup."""
    place = Place(request, slug, code)
    items = MenuItem.objects.public().filter(branch=place.branch)
    orders = place.orders(request)
    calls = Call.objects.filter(sitting=place.sitting, answered=None) if place.sitting else []
    lines = place.basket(request)

    def get_context():
        chosen = {line.item_id: line.quantity for line in lines}
        found = list(items)
        for item in found:
            item.chosen = chosen.get(item.pk, 0)
        return {
            "place": place,
            "branch": place.branch,
            "closes": place.branch.closes_at(),
            "sections": [
                (section, list(group))
                for section, group in groupby(found, lambda i: i.dish.section)
            ],
            "basket": add_up(lines),
            "orders": orders.with_total().prefetch_related("lines"),
            "bill": service.bill(place.sitting) if place.sitting else 0,
            "called": {call.kind: call for call in calls},
        }

    depends_on = [
        place.can_order,
        place.sitting and place.sitting.pk,
        list(
            items.values_list(
                "pk", "is_sold_out", "price_here", "dish__name", "dish__about", "dish__contains"
            )
        ),
        list(orders.values_list("pk", "status")),
        [call.pk for call in calls],
        [(line.item_id, line.quantity) for line in lines],
    ]
    return live_page(request, "website/menu.html", depends_on, get_context, every=4)


@require_POST
def basket(request, slug=None, code=None):
    """Buttons send ``change`` as in "12:1" or "12:-1". Remarks come along, so none is lost."""
    place = Place(request, slug, code)
    is_review = request.POST.get("back") == "order"
    if is_review:
        keep_words(request, place)
    if change := request.POST.get("change"):
        number, _, by = change.partition(":")
        if not number.isdecimal() or len(number) > 18 or by not in ("1", "-1"):
            raise Http404
        items = MenuItem.objects.public().filter(branch=place.branch)
        item = get_object_or_404(items, pk=number)
        if by == "1" and not place.can_order:
            messages.error(request, "We can’t take orders here at the moment.")
        else:
            try:
                service.change_basket(guest(request, make=True), place.key, item, int(by))
            except service.Problem as problem:
                messages.error(request, str(problem))
    if is_review and place.basket(request):
        return redirect(place.order_url)
    return redirect(place.url)


def keep_words(request, place):
    """What was typed on the page before sending, whichever button was pressed."""
    for line in place.basket(request):
        remark = request.POST.get(f"remark-{line.pk}")
        if remark is not None:
            remark = " ".join(remark.replace("\0", "").split())[:120]
            BasketLine.objects.filter(pk=line.pk).update(remark=remark)
    if not place.table:
        request.session["words"] = {
            name: request.POST.get(name, "").replace("\0", "")[:60]
            for name in ("name", "phone", "at")
        }


@never_cache
def order(request, slug=None, code=None):
    """The last look before sending. For pickup, it asks for a name and a phone number."""
    place = Place(request, slug, code)
    form = None
    status = 200
    if request.method == "POST":
        keep_words(request, place)
        details = {}
        if not place.table:
            form = PickupForm(request.POST, branch=place.branch)
            # For a table there's a limit of its own: a whole restaurant can have one address.
            if too_many(request, "pickup", limit=30):
                form.add_error(None, "That’s a lot at once. Try again in ten minutes, or phone us.")
            if form.is_valid():
                data = form.cleaned_data
                details = {"name": data["name"], "phone": data["phone"], "pickup_at": data["at"]}
        if form is None or form.is_valid():
            try:
                sent = (
                    service.place_order(
                        place.branch, guest(request), place.key, sitting=place.sitting, **details
                    )
                    if place.can_order
                    else None
                )
            except service.Problem as problem:
                messages.error(request, str(problem))
            else:
                if sent and not place.table:
                    return redirect(sent)
                if sent:
                    messages.success(request, f"Order {sent.number} is at the kitchen.")
                else:
                    messages.error(request, "We can’t take orders here at the moment.")
                return redirect(place.url)
        status = 422
    lines = place.basket(request)
    if not lines:
        return redirect(place.url)
    if form is None and not place.table:
        form = PickupForm(branch=place.branch, initial=request.session.get("words"))
    context = {
        "place": place,
        "branch": place.branch,
        "lines": lines,
        "basket": add_up(lines),
        "form": form,
    }
    return render(request, "website/order.html", context, status=status)


@require_POST
def call(request, code):
    place = Place(request, code=code)
    if request.POST.get("kind") not in Call.Kind.values:
        raise Http404
    try:
        service.call(place.table, request.POST["kind"])
    except service.Problem as problem:
        messages.error(request, str(problem))
    return redirect(place.url)


def progress(request, code):
    """How far one order is. Anyone with the address can see it, so no name or phone number."""
    orders = Order.objects.select_related("branch", "sitting__table")
    found = get_object_or_404(orders, code=code)

    def get_context():
        return {
            "order": shown(orders.with_total().prefetch_related("lines").get(pk=found.pk)),
            "branch": found.branch,
            "is_mine": bool(found.owner) and found.owner == guest(request),
        }

    return live_page(request, "website/progress.html", [found.status], get_context)
