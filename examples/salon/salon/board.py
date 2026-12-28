"""
The day at the salon, on the first page of Backroom. It's a part of the home page, so Backroom keeps
it up to date by itself: see ``HOME`` and ``HOME_REFRESH`` in the settings.
"""

from datetime import date, time, timedelta

from django.urls import reverse
from django.utils import timezone

from .models import QUARTER, Booking, Stylist
from .times import Plan, around, at

FURTHEST = timedelta(days=750)


def home(request):
    if not request.user.has_perm("salon.view_booking"):
        return []
    return [Board(request)]


def chosen_day(request):
    today = timezone.localdate()
    try:
        day = date.fromisoformat(request.GET.get("day", ""))
    except ValueError:
        return today
    return min(max(day, today - FURTHEST), today + FURTHEST)


def address(day):
    """Today has no date in its address, so that the page is still right tomorrow."""
    page = reverse("admin:index")
    return page if day == timezone.localdate() else f"{page}?day={day}"


class Board:
    template = "salon/board.html"
    width = "full"

    def __init__(self, request):
        user = request.user
        self.day = chosen_day(request)
        self.today = timezone.localdate()
        self.before_url = address(self.day - timedelta(days=1))
        self.today_url = address(self.today)
        self.after_url = address(self.day + timedelta(days=1))
        self.may_add = user.has_perm("salon.add_booking")
        self.may_run = user.has_perm("salon.run_booking")
        self.now = timezone.now()

        start, end = around(self.day)
        bookings = Booking.objects.filter(starts__gte=start, starts__lt=end)
        stylists = Stylist.objects.all()
        if not user.has_perm("salon.see_every_booking"):
            stylists = stylists.filter(user=user)
            bookings = bookings.filter(stylist__user=user)
        bookings = list(bookings.select_related("service", "stylist").order_by("starts"))
        plan = Plan(stylists, self.day, self.day)
        held = [b for b in bookings if b.status in Booking.HOLDING]
        self.gone = [b for b in bookings if b.status not in Booking.HOLDING]
        self.count = len(held)
        self.sum = sum(b.price for b in held)

        columns = []
        for stylist in plan.stylists:
            working = plan.working(stylist, self.day)
            mine = [b for b in held if b.stylist_id == stylist.pk]
            if working or mine or not user.has_perm("salon.see_every_booking"):
                columns.append((stylist, working, mine))
        # From the first quarter that anybody works or has somebody, to the last.
        edges = [q for _, working, _ in columns for q in working]
        edges += [q for b in held for q in (b.starts, b.ends - QUARTER)]
        self.first = min(edges, default=at(self.day, time()))
        self.rows = (max(edges, default=self.first) - self.first) // QUARTER + 1
        self.columns = [
            {
                "stylist": stylist,
                "pieces": sorted(
                    [self.draw(b, working) for b in mine] + self.gaps(stylist, working, plan),
                    key=lambda piece: piece["at"],
                ),
                "is_away": not working,
            }
            for stylist, working, mine in columns
        ]
        self.hours = [
            {"at": n + 1, "time": self.first + QUARTER * n}
            for n in range(self.rows if columns else 0)
            if (self.first + QUARTER * n).minute == 0
        ]
        is_now = columns and self.first <= self.now < self.first + QUARTER * self.rows
        self.now_at = self.row(self.now) if is_now else None

    def row(self, moment):
        return (moment - self.first) // QUARTER + 1

    def draw(self, booking, working):
        """With the button for what comes next. Everything else is on its own page."""
        step, label = {
            Booking.Status.BOOKED: ("arrive", "Arrived"),
            Booking.Status.ARRIVED: ("finish", "Done"),
        }.get(booking.status, (None, None))
        if not self.may_run or self.day > self.today:
            step = None
        count = booking.minutes // 15
        quarters = {booking.starts + QUARTER * n for n in range(count)}
        return {
            "it": booking,
            "at": self.row(booking.starts),
            "rows": count,
            "url": reverse("admin:salon_booking_change", args=[booking.pk]),
            "label": label,
            "step": step
            and reverse("admin:salon_booking_action", args=["row", step, booking.pk])
            + f"?board={self.day}",
            "is_late": booking.status == Booking.Status.BOOKED
            and booking.starts + QUARTER <= self.now,
            "is_outside": not quarters <= set(working),
        }

    def gaps(self, stylist, working, plan):
        """What's free, as one piece each, from now on."""
        free = [q for q in working if (stylist.pk, q) not in plan.taken and q + QUARTER > self.now]
        found = []
        for quarter in free:
            if found and found[-1]["ends"] == quarter:
                found[-1]["ends"] += QUARTER
                found[-1]["rows"] += 1
            else:
                found.append(
                    {
                        "starts": quarter,
                        "ends": quarter + QUARTER,
                        "rows": 1,
                        "at": self.row(quarter),
                    }
                )
        return found
