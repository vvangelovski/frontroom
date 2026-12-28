from backroom.dashboard import Number, Table
from django.urls import reverse

from .models import Ticket, TicketKind


def home(request):
    if not request.user.has_perm("event.view_ticket"):
        return []
    page = reverse("admin:event_ticket_changelist")
    tickets = Ticket.objects.exclude(status="cancelled")
    parts = [
        Number("Tickets", tickets.count(), url=page),
        Number("Here already", tickets.exclude(arrived=None).count()),
        Number(
            "Not paid yet",
            tickets.filter(status="reserved").count(),
            url=f"{page}?status__exact=reserved",
        ),
    ]
    if request.user.has_perm("event.view_ticketkind"):
        kinds = TicketKind.objects.with_left()
        rows = [[kind, kind.places, kind.left] for kind in kinds]
        parts.append(Table("What’s left", ["Ticket", "Places", "Left"], rows))
    return parts
