"""Which times are free. Only reads, and promises nothing: ``Booking.save()`` has the last word."""

from collections import defaultdict
from datetime import UTC, datetime, time, timedelta

from django.utils import timezone

from .models import QUARTER, Hours, Quarter, Stylist, TimeOff

NOTICE = timedelta(hours=2)  # Online, not less than this before the start.
AHEAD = 60  # Days.


def last_day():
    return timezone.localdate() + timedelta(days=AHEAD)


def at(day, clock):
    """This time of the clock on that day, as a moment."""
    return timezone.make_aware(datetime.combine(day, clock)).astimezone(UTC)


def around(day):
    """The first moment of that day, and of the next. On two days a year that isn't 24 hours."""
    return at(day, time()), at(day + timedelta(days=1), time())


def up_to_the_quarter(moment):
    """The next quarter hour, or this one."""
    over = timedelta(
        minutes=moment.minute % 15, seconds=moment.second, microseconds=moment.microsecond
    )
    return moment + (QUARTER - over) if over else moment


class Plan:
    """
    The hours, time off and bookings of some stylists for some days, from four queries however
    many there are. ``without`` is a booking that's being moved: its own time counts as free.
    """

    def __init__(self, stylists, first, last, without=None):
        self.stylists = list(stylists)
        self.first, self.last = first, last
        start, end = around(first)[0], around(last)[1]
        keys = [stylist.pk for stylist in self.stylists]
        self.hours = defaultdict(list)
        for hours in Hours.objects.filter(stylist__in=keys):
            self.hours[hours.stylist_id, hours.weekday].append((hours.starts, hours.ends))
        self.off = list(TimeOff.objects.filter(starts__lt=end, ends__gt=start))
        taken = Quarter.objects.filter(stylist__in=keys, starts__gte=start, starts__lt=end)
        if without:
            taken = taken.exclude(booking=without)
        self.taken = set(taken.values_list("stylist", "starts"))

    def working(self, stylist, day):
        """The quarters that this stylist is there, busy or not."""
        off = [o for o in self.off if o.stylist_id in (None, stylist.pk)]
        found = []
        for starts, ends in self.hours[stylist.pk, day.weekday()]:
            quarter, end = up_to_the_quarter(at(day, starts)), at(day, ends)
            while quarter + QUARTER <= end:
                if not any(o.starts < quarter + QUARTER and o.ends > quarter for o in off):
                    found.append(quarter)
                quarter += QUARTER
        return sorted(set(found))

    def open(self, stylist, day):
        """The quarters that are free."""
        return {q for q in self.working(stylist, day) if (stylist.pk, q) not in self.taken}

    def starts(self, stylist, day, minutes):
        """When something that takes so long can start."""
        free = self.open(stylist, day)
        count = minutes // 15
        return sorted(q for q in free if all(q + QUARTER * n in free for n in range(count)))

    def busy(self, stylist, day):
        """How many quarters are taken on that day."""
        start, end = around(day)
        return sum(1 for key, q in self.taken if key == stylist.pk and start <= q < end)


def able(service):
    """Those who can be booked online for this."""
    return Stylist.objects.public().filter(services=service)


def offered(service, stylists, first, last, without=None):
    """
    What strangers can choose: ``{day: {start: [stylists]}}``, those with the emptiest day first.
    Every day from ``first`` to ``last`` is in it, also those with nothing free.
    """
    first = max(first, timezone.localdate())
    last = min(last, last_day())
    days = [first + timedelta(days=n) for n in range((last - first).days + 1)]
    if not days:
        return {}
    earliest = timezone.now() + NOTICE
    minutes = without.minutes if without else service.minutes
    plan = Plan(stylists, first, last, without)
    found = {}
    for day in days:
        times = defaultdict(list)
        for stylist in sorted(plan.stylists, key=lambda s: (plan.busy(s, day), s.pk)):
            for start in plan.starts(stylist, day, minutes):
                if start >= earliest:
                    times[start].append(stylist)
        found[day] = dict(sorted(times.items()))
    return found
