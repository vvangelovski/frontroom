from datetime import timedelta

from django.utils import timezone
from wagtail import blocks

from frontroom.datablocks import DataBlock
from salon.models import QUARTER, Service, Stylist
from salon.times import NOTICE, Plan


class FreeTimesBlock(DataBlock):
    """The next day with something free, as a comb: a long tooth is a free quarter of an hour."""

    def get_records(self, value, request):
        today = timezone.localdate()
        earliest = timezone.now() + NOTICE
        plan = Plan(Stylist.objects.public(), today, today + timedelta(days=13))
        for number in range(14):
            day = today + timedelta(days=number)
            free = {s: sorted(plan.open(s, day)) for s in plan.stylists}
            free = {s: [q for q in quarters if q >= earliest] for s, quarters in free.items()}
            if any(free.values()):
                return self.comb(day, free, plan)
        return None

    def comb(self, day, free, plan):
        working = [q for s in plan.stylists for q in plan.working(s, day)]
        quarters = []
        quarter = min(working)
        while quarter <= max(working):
            quarters.append(quarter)
            quarter += QUARTER
        open_to_all = {q for found in free.values() for q in found}
        return {
            "day": day,
            "is_today": day == timezone.localdate(),
            "teeth": [{"at": q, "is_free": q in open_to_all} for q in quarters],
            "stylists": [(s, found[0]) for s, found in free.items() if found],
            "count": len(free),
        }

    class Meta:
        icon = "time"
        label = "Free times"
        description = "The next day with free times, drawn as a comb. Follows the bookings."
        template = "website/blocks/times.html"
        live = 15


class ServicesBlock(DataBlock):
    heading = blocks.CharBlock(default="Prices", max_length=100)

    def get_records(self, value, request):
        return Service.objects.public()

    class Meta:
        icon = "tag"
        label = "Price list"
        description = "Every service on the website, each with a link to book it."
        template = "website/blocks/services.html"


class StylistsBlock(DataBlock):
    heading = blocks.CharBlock(default="Who cuts", max_length=100)

    def get_records(self, value, request):
        return Stylist.objects.public().prefetch_related("services", "hours")

    class Meta:
        icon = "group"
        label = "Stylists"
        description = "Everyone who can be booked online, with their days."
        template = "website/blocks/stylists.html"
