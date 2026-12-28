from datetime import timedelta
from itertools import groupby

from django.utils import timezone
from wagtail import blocks

from event.models import Room, Session, Speaker, TicketKind
from frontroom.datablocks import DataBlock

from .forms import TicketForm

STEP = 15  # Minutes for one line of the timetable.


class TimetableBlock(DataBlock):
    heading = blocks.CharBlock(default="Timetable", max_length=100)

    def get_records(self, value, request):
        return Session.objects.select_related("room").prefetch_related("speakers")

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        rooms = list(Room.objects.all())
        columns = {room.pk: place for place, room in enumerate(rooms, 2)}
        context["rooms"] = rooms
        context["days"] = [
            self.lay_out(day, list(found), columns)
            for day, found in groupby(
                context["records"], lambda s: timezone.localtime(s.start).date()
            )
        ]
        return context

    def lay_out(self, day, sessions, columns):
        """Which lines and which column of the grid each session takes. The names are in line 1."""
        first = min(session.start for session in sessions)
        for session in sessions:
            session.line = (session.start - first) // timedelta(minutes=STEP) + 2
            session.lines = max(-(-session.minutes // STEP), 1)
            session.column = columns.get(session.room_id)
        starts = {session.start: session.line for session in sessions}
        return {"date": day, "sessions": sessions, "starts": sorted(starts.items())}

    class Meta:
        icon = "calendar-alt"
        label = "Timetable"
        description = "The programme by day and room. Changes show up by themselves."
        template = "website/blocks/timetable.html"
        live = 15


class SpeakersBlock(DataBlock):
    heading = blocks.CharBlock(default="Speakers", max_length=100)

    def get_records(self, value, request):
        return Speaker.objects.filter(sessions__is_cancelled=False).distinct()

    class Meta:
        icon = "group"
        label = "Speakers"
        template = "website/blocks/speakers.html"


class TicketsBlock(DataBlock):
    heading = blocks.CharBlock(default="Tickets", max_length=100)

    def get_records(self, value, request):
        return TicketKind.objects.filter(is_on_sale=True).with_left()

    class Meta:
        icon = "tag"
        label = "Tickets"
        description = "What’s on sale and how many are left, with a form to reserve one."
        template = "website/blocks/tickets.html"
        form_class = TicketForm
