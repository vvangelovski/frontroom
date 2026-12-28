from datetime import timedelta
from urllib.parse import urlencode

from django.utils import timezone
from wagtail import blocks

from frontroom.datablocks import DataBlock
from frontroom.private import PrivateDataBlock
from salon import access
from salon.booking import can_change
from salon.models import QUARTER, Service, Stylist
from salon.times import NOTICE, Plan

from .forms import ACTIONS, DayForm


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


def shown(booking):
    """All that a customer sees of it, named one by one. The template never gets the booking itself."""
    return {
        "number": booking.pk,
        "starts": booking.starts,
        "status": booking.status,
        "status_label": booking.get_status_display(),
        "service": booking.service.name,
        "stylist": booking.stylist.name,
        "minutes": booking.minutes,
        "price": booking.price,
        "is_from": booking.service.is_from,
        "seen": booking.seen,
        "can_change": can_change(booking),
        "events": [
            {
                "at": event.at,
                "kind": event.kind,
                "label": event.get_kind_display(),
                "starts": event.starts,
            }
            for event in booking.events.all()
        ],
    }


def made_up():
    """For Wagtail's preview, where there's no customer."""
    day = timezone.localtime().replace(hour=10, minute=0, second=0, microsecond=0)
    starts = day + timedelta(days=7)
    return {
        "number": 0,
        "starts": starts,
        "status": "booked",
        "status_label": "Booked",
        "service": "Wash and cut",
        "stylist": "a stylist",
        "minutes": 45,
        "price": 38,
        "can_change": True,
        "events": [{"at": day, "kind": "booked", "label": "Booked", "starts": starts}],
    }


class AppointmentBlock(PrivateDataBlock):
    """One booking of whoever looks at it, and what they can do with it."""

    heading = blocks.CharBlock(default="Your appointment", max_length=100)
    help = blocks.TextBlock(required=False, max_length=500, label="Text beside the forms")
    nothing = blocks.TextBlock(
        default="There’s nothing to show here. A link may be too old, or your login doesn’t have "
        "this appointment.",
        max_length=500,
        label="Text without an appointment",
    )
    layout = blocks.ChoiceBlock(
        [("under", "Forms under the details"), ("beside", "Forms beside the details")],
        default="under",
    )

    def get_own(self, value, request):
        if visit := access.find(request):
            access.note_visit(request, visit)
            return shown(visit.booking)
        return None

    def get_sample(self, value):
        return made_up()

    def get_form(self, value, request, data=None, files=None):
        """Only for what was sent. Those that wait for a visitor are ``actions`` in the template."""
        form_class = data and ACTIONS.get(data.get("action"))
        visit = form_class and access.find(request)
        return self.make_form(form_class, visit, data["block"], request, data) if visit else None

    def make_form(self, form_class, visit, block_id, request, data=None):
        # Both searches and "sent" are for this block. The other one on the page starts afresh.
        query = urlencode({"booking": visit.booking.pk, "sent": block_id})
        return form_class(
            data,
            visit=visit,
            address=f"{request.path}?{query}#block-{block_id}",
            auto_id=f"id_%s_{form_class.name}_{block_id}",
        )

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        request, block_id, sent = context.get("request"), context["block_id"], context["form"]
        context["actions"] = []
        if sent:
            # Its form may be gone, because it isn't possible any more. The reason isn't.
            context["problem"] = sent.non_field_errors()
        # Without an id that lasts, a form couldn't be found again.
        if context["is_sample"] or not context["records"] or not block_id:
            return context
        visit = access.find(request)
        if visit and context["records"]["can_change"]:
            day = getattr(context["filters"], "cleaned_data", {}).get("day")
            for name, form_class in ACTIONS.items():
                form = sent if sent and sent.name == name else None
                form = form or self.make_form(form_class, visit, block_id, request)
                form.show(visit, day)
                context["actions"].append(form)
                if form is sent:
                    context["problem"] = None  # It says so itself.
        return context

    class Meta:
        icon = "calendar-check"
        label = "Own appointment"
        description = (
            "For a customer who has a link or an account: when it is, and to move or cancel it."
        )
        template = "website/blocks/appointment.html"
        filter_class = DayForm
        live = 5


class AppointmentsBlock(PrivateDataBlock):
    """All bookings of an account. A link has no list, whatever is on the page."""

    heading = blocks.CharBlock(default="All your appointments", max_length=100)
    nothing = blocks.TextBlock(
        default="Nothing yet. What you book while you’re signed in shows here.",
        max_length=500,
        label="Text without appointments",
    )

    def get_own(self, value, request):
        mine = access.own(request)
        return mine and [
            {
                "number": booking.pk,
                "starts": booking.starts,
                "service": booking.service.name,
                "stylist": booking.stylist.name,
                "status_label": booking.get_status_display(),
            }
            for booking in mine.order_by("-starts")[:50]
        ]

    def get_sample(self, value):
        return [made_up()]

    def get_context(self, value, parent_context=None):
        from .models import appointment_page

        context = super().get_context(value, parent_context)
        if context["records"] and not context["is_sample"]:
            page = appointment_page(context["request"])
            context["address"] = page and page.get_url(context["request"])
        return context

    class Meta:
        icon = "list-ul"
        label = "Own appointments, the list"
        description = "For a customer who signed in. Others are asked to."
        template = "website/blocks/appointments.html"
        live = 15
