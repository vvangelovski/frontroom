from datetime import timedelta

from backroom.dashboard import Chart, Number, Table
from django.db.models import Count, F, Q, Sum
from django.urls import reverse
from django.utils import timezone

from .models import Branch, MenuItem, Order, OrderLine
from .money import money
from .screens import screens_for

# With more restaurants than this, one line for each says more than buttons and colours.
FEW = 6


class Screens:
    template = "dining/screens_part.html"
    width = "full"

    def __init__(self, branches):
        self.branches = branches


def may_see_screens(request):
    return bool(screens_for(request.user))


def home(request):
    user = request.user
    branches = Branch.objects.for_staff(user).public()
    parts = []
    screens = screens_for(user)
    # Head office gets the same links in a table with figures instead, further down.
    if screens and (len(screens) <= FEW or not user.has_perm("dining.view_takings")):
        parts.append(Screens(screens))
    if user.has_perm("dining.view_menuitem"):
        gone = MenuItem.objects.filter(branch__in=branches, is_sold_out=True)
        page = reverse("admin:dining_menuitem_changelist")
        parts.append(
            Table(
                f"Sold out: {gone.count()}",
                ["Dish", "Restaurant"],
                [
                    [item.dish.name, item.branch.name]
                    for item in gone.select_related("dish", "branch")[:8]
                ],
                empty="Nothing. Everything can be ordered.",
                url=f"{page}?is_sold_out__exact=1",
            )
        )
    if not user.has_perm("dining.view_takings"):
        return parts

    today = timezone.localdate()
    orders = Order.objects.filter(branch__in=branches).exclude(status=Order.Status.CANCELLED)
    lines = OrderLine.objects.filter(order__in=orders)
    amount = Sum(F("price") * F("quantity"))
    page = reverse("admin:dining_order_changelist")
    # By restaurant, in one query however many there are.
    counts = {
        row["branch"]: row
        for row in orders.order_by()
        .values("branch")
        .annotate(
            today=Count("pk", filter=Q(day=today)),
            waiting=Count("pk", filter=Q(status__in=["new", "cooking"])),
        )
        .filter(Q(today__gt=0) | Q(waiting__gt=0))
    }
    days = [today - timedelta(days=n) for n in range(6, -1, -1)]
    taken = {
        (row["order__branch"], row["order__day"]): row["sum"]
        for row in lines.filter(order__day__gte=days[0])
        .order_by()
        .values("order__branch", "order__day")
        .annotate(sum=amount)
    }
    best = (
        lines.filter(order__day__gte=days[0])
        .order_by()
        .values("name")
        .annotate(sold=Sum("quantity"))
        .order_by("-sold", "name")[:8]
    )
    places = list(branches)
    if len(places) <= FEW:
        series = {b.name: [float(taken.get((b.pk, day), 0)) for day in days] for b in places}
    else:
        series = {
            "All restaurants": [
                float(sum(v for (_, on), v in taken.items() if on == day)) for day in days
            ]
        }
    if len(places) > 1:
        parts.insert(0, by_restaurant(places, counts, taken, today, dict(screens)))
    return [
        Number(
            "Orders today",
            sum(row["today"] for row in counts.values()),
            url=f"{page}?day__exact={today}",
        ),
        Number("At the kitchen now", sum(row["waiting"] for row in counts.values())),
        Number(
            "Ordered today",
            money(sum(v for (_, day), v in taken.items() if day == today)),
            note="Without cancelled orders",
        ),
        *parts,
        Table(
            "Ordered most this week",
            ["Dish", "How many"],
            [[row["name"], row["sold"]] for row in best],
            empty="No orders yet.",
        ),
        Chart(
            "Orders in the last seven days",
            labels=[f"{day:%a} {day.day}" for day in days],
            series=series,
            kind="column",
            note="In money, without cancelled orders.",
            width="full",
        ),
    ]


def by_restaurant(places, counts, taken, today, screens):
    """The busiest kitchen first, because that's where somebody may have to help."""
    rows = []
    for branch in places:
        row = counts.get(branch.pk, {"today": 0, "waiting": 0})
        links = dict(screens.get(branch, []))
        rows.append(
            (
                -row["waiting"],
                branch.name,
                [
                    (branch.name, reverse("admin:dining_branch_change", args=[branch.pk])),
                    row["today"],
                    money(taken.get((branch.pk, today), 0)),
                    (f"{row['waiting']} waiting", links["Kitchen"])
                    if "Kitchen" in links
                    else row["waiting"],
                    ("Tables", links["Tables"]) if "Tables" in links else "",
                ],
            )
        )
    return Table(
        "Restaurants today",
        ["Restaurant", "Orders", "Ordered", "Kitchen", "Tables"],
        [row for *_, row in sorted(rows, key=lambda r: r[:2])],
        width="full",
    )
