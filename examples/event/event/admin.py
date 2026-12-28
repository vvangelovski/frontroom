from backroom.actions import action
from django.contrib import admin
from django.utils import timezone

from .models import Room, Session, Speaker, Ticket, TicketKind


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    icon = "map-pin"
    list_display = ["name", "position"]


@admin.register(Speaker)
class SpeakerAdmin(admin.ModelAdmin):
    icon = "megaphone"
    list_display = ["name", "about"]
    search_fields = ["name"]
    prepopulated_fields = {"slug": ["name"]}


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    icon = "calendar-clock"
    list_display = ["title", "kind", "room", "start", "minutes", "notice", "is_cancelled"]
    list_editable = ["notice"]
    list_filter = ["kind", "room", "start"]
    list_select_related = ["room"]
    search_fields = ["title", "speakers__name"]
    prepopulated_fields = {"slug": ["title"]}
    autocomplete_fields = ["speakers"]
    conditional_fields = {"speakers": {"kind": ["talk", "workshop"]}}
    fieldsets = [
        (None, {"fields": ["title", "kind", "speakers", "summary"]}),
        ("Time and place", {"fields": ["room", "start", "minutes"]}),
        ("On the day", {"fields": ["notice", "is_cancelled"]}),
        ("Address", {"fields": ["slug"]}),
    ]


@admin.register(TicketKind)
class TicketKindAdmin(admin.ModelAdmin):
    icon = "tag"
    list_display = ["name", "price", "places", "left", "is_on_sale"]

    def get_queryset(self, request):
        return super().get_queryset(request).with_left()

    @admin.display(description="Left", ordering="left")
    def left(self, kind):
        return kind.left


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    """For the organisers, and for whoever is at the door."""

    icon = "ticket"
    list_display = ["name", "kind", "short_code", "status", "arrived"]
    list_filter = ["status", "kind", ("arrived", admin.EmptyFieldListFilter)]
    list_select_related = ["kind"]
    search_fields = ["name", "email"]
    readonly_fields = ["short_code", "status", "reserved", "arrived"]
    status_labels = {"status": {"reserved": "warning", "paid": "success", "cancelled": "neutral"}}
    row_actions = object_actions = ["admit", "pay", "cancel"]

    @admin.display(description="Code")
    def short_code(self, ticket):
        return ticket.short_code

    def get_search_results(self, request, queryset, search_term):
        found, more = super().get_search_results(request, queryset, search_term)
        code = search_term.strip().lower()
        if len(code) == 6 and set(code) <= set("0123456789abcdef"):
            found |= queryset.filter(code__startswith=code)
        return found, more

    def has_admit_permission(self, request, obj=None):
        may = request.user.has_perm("event.admit_ticket")
        return may and (obj is None or (obj.status == "paid" and not obj.arrived))

    def has_pay_permission(self, request, obj=None):
        may = request.user.has_perm("event.admit_ticket")
        return may and (obj is None or obj.status == "reserved")

    def has_cancel_permission(self, request, obj=None):
        may = request.user.has_perm("event.change_ticket")
        return may and (obj is None or (obj.status != "cancelled" and not obj.arrived))

    def note(self, request, ticket, message):
        ticket.save()
        self.log_change(request, ticket, message)
        self.message_user(request, f"{ticket}: {message}")

    @action(description="Let in", permissions=["admit"])
    def admit(self, request, ticket):
        ticket.arrived = timezone.now()
        self.note(request, ticket, "Is here.")

    @action(description="Paid", permissions=["pay"])
    def pay(self, request, ticket):
        ticket.status = Ticket.Status.PAID
        self.note(request, ticket, "Has paid.")

    @action(description="Cancel", permissions=["cancel"], danger=True)
    def cancel(self, request, ticket):
        ticket.status = Ticket.Status.CANCELLED
        self.note(request, ticket, "Cancelled.")
