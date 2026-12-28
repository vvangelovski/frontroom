from datetime import date, datetime

from backroom.actions import action
from django import forms
from django.contrib import admin, messages
from django.shortcuts import redirect
from django.utils import timezone

from frontroom.admin import OwnedAdmin

from . import access, letters
from . import booking as book
from .board import address
from .models import AccessEntry, Booking, Hours, Service, Stylist, Taken, TimeOff
from .times import Plan

Status = Booking.Status


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    icon = "tag"
    list_display = ["name", "group", "minutes", "price", "is_from", "is_listed"]
    list_filter = ["group", "is_listed"]
    search_fields = ["name", "about"]
    prepopulated_fields = {"slug": ["name"]}

    def view_on_site(self, service):
        shown = Service.objects.public().filter(pk=service.pk).exists()
        return service.get_absolute_url() if shown else None


class HoursInline(admin.TabularInline):
    model = Hours
    extra = 0


@admin.register(Stylist)
class StylistAdmin(admin.ModelAdmin):
    icon = "users"
    list_display = ["name", "is_listed", "phone"]
    search_fields = ["name"]
    prepopulated_fields = {"slug": ["name"]}
    filter_horizontal = ["services"]
    inlines = [HoursInline]


@admin.register(TimeOff)
class TimeOffAdmin(admin.ModelAdmin):
    icon = "calendar"
    list_display = ["who", "starts", "ends", "reason"]
    list_filter = ["stylist"]
    list_select_related = ["stylist"]
    date_hierarchy = "starts"

    @admin.display(description="Who", ordering="stylist__name")
    def who(self, off):
        return off.stylist or "The whole salon"

    def save_model(self, request, off, form, change):
        super().save_model(request, off, form, change)
        # It may be an illness, so it can't be refused. But nobody else tells these people.
        hit = off.bookings().filter(status=Status.BOOKED, starts__gt=timezone.now())
        if names := [str(b) for b in hit.order_by("starts")[:10]]:
            self.message_user(
                request,
                f"Booked in that time already, please move or cancel: {'; '.join(names)}.",
                messages.WARNING,
            )


class BookingForm(forms.ModelForm):
    def clean(self):
        cleaned = super().clean()
        if self.instance.pk and "service" in self.changed_data:
            # Another service takes another time and price, unless they were changed as well.
            for name in ("minutes", "price"):
                if name not in self.changed_data:
                    cleaned[name] = None
        if cleaned.get("stylist"):
            # Before the check of the model for others at that time, so that nobody can book
            # between the check and the save.
            self.instance.stylist = cleaned["stylist"]
            self.instance.lock()
        return cleaned


@admin.register(Booking)
class BookingAdmin(OwnedAdmin, admin.ModelAdmin):
    owner_path = "stylist__user"
    sees_all = "salon.see_every_booking"
    icon = "calendar-clock"
    form = BookingForm
    list_display = ["name", "starts", "service", "stylist", "status", "is_online"]
    list_filter = ["status", "stylist", "service", "is_online"]
    list_select_related = ["service", "stylist"]
    search_fields = ["name", "email", "phone"]
    date_hierarchy = "starts"
    readonly_fields = ["status", "is_online", "created"]
    unrecorded_fields = ["email", "phone", "wish", "note"]
    fieldsets = [
        (None, {"fields": ["service", "stylist", "starts", "minutes", "price"]}),
        ("Customer", {"fields": ["name", "email", "phone", "wish"]}),
        ("Salon", {"fields": ["note", "status", "is_online", "created"]}),
    ]
    status_labels = {
        "status": {
            Status.BOOKED: "info",
            Status.ARRIVED: "warning",
            Status.DONE: "success",
            Status.MISSED: "danger",
            Status.CANCELLED: "neutral",
        }
    }
    row_actions = ["arrive", "finish"]
    object_actions = ["arrive", "finish", "miss", "cancel", "put_back", "stop_links"]

    def get_changeform_initial_data(self, request):
        """The board links to a time with ?starts=2027-01-08T10:15."""
        found = super().get_changeform_initial_data(request)
        if "starts" in found:
            try:
                starts = datetime.fromisoformat(found["starts"])
                found["starts"] = starts if starts.tzinfo else timezone.make_aware(starts)
            except (ValueError, OverflowError):
                del found["starts"]
        return found

    def save_model(self, request, obj, form, change):
        if change:
            # The customer may have cancelled since this page was opened.
            obj.status = Booking.objects.values_list("status", flat=True).get(pk=obj.pk)
        is_new_time = not change or {"starts", "stylist"} & set(form.changed_data)
        if is_new_time:
            obj.reminded_of = None
            book.needs_no_reminder(obj)
        super().save_model(request, obj, form, change)
        if obj.status != Status.BOOKED:
            return
        if not is_new_time:
            if "email" in form.changed_data:
                # Saving has stopped the links of the old address.
                self.write_to(request, obj, "link")
            return
        self.warn(request, obj)
        self.write_to(request, obj, "moved" if change else "booked")

    def write_to(self, request, obj, kind):
        if obj.starts > timezone.now() and obj.email:
            letters.send_after(obj, kind)
            self.message_user(request, f"{obj.name} gets an email about it.")

    def warn(self, request, obj):
        """The desk may do what customers can't. They should only know that they did."""
        day = timezone.localdate(obj.starts)
        there = set(Plan([obj.stylist], day, day).working(obj.stylist, day))
        if not set(obj.quarters.values_list("starts", flat=True)) <= there:
            self.message_user(
                request, f"{obj.stylist} isn’t at work all of that time.", messages.WARNING
            )

    # What can be done with one. Without a booking, Backroom asks whether the button shows at all.

    def may(self, request, obj, permission, *statuses):
        return request.user.has_perm(f"salon.{permission}") and (
            obj is None or obj.status in statuses
        )

    def has_arrive_permission(self, request, obj=None):
        return self.may(request, obj, "run_booking", Status.BOOKED)

    has_miss_permission = has_arrive_permission

    def has_finish_permission(self, request, obj=None):
        return self.may(request, obj, "run_booking", Status.ARRIVED)

    def has_call_off_permission(self, request, obj=None):
        return self.may(request, obj, "cancel_booking", Status.BOOKED)

    def has_put_back_permission(self, request, obj=None):
        return self.may(
            request, obj, "cancel_booking",
            Status.ARRIVED, Status.DONE, Status.MISSED, Status.CANCELLED,
        )  # fmt: skip

    def go(self, request, obj, status, *only_from):
        try:
            done = book.step(obj, status, only_from)
        except book.TooLate:
            self.message_user(request, f"{obj.name}: somebody was faster.", messages.ERROR)
        except Taken:
            self.message_user(
                request, f"{obj.stylist} has somebody else at that time now.", messages.ERROR
            )
        else:
            self.log_change(request, done, f"{done.get_status_display()}.")
            self.message_user(request, f"{done.name}: {done.get_status_display()}.")
        # A button in a list leads back to the list. Those on the board lead back to the board.
        try:
            return redirect(address(date.fromisoformat(request.GET["board"])))
        except (KeyError, ValueError):
            return None

    @action(description="Arrived", permissions=["arrive"], primary=True)
    def arrive(self, request, obj):
        return self.go(request, obj, Status.ARRIVED, Status.BOOKED)

    @action(description="Done", permissions=["finish"], primary=True)
    def finish(self, request, obj):
        return self.go(request, obj, Status.DONE, Status.ARRIVED)

    @action(
        description="Didn’t come",
        permissions=["miss"],
        confirm="Mark as didn’t come? Others can have the time then.",
    )
    def miss(self, request, obj):
        return self.go(request, obj, Status.MISSED, Status.BOOKED)

    @action(
        description="Cancel the booking",
        permissions=["call_off"],
        confirm="Cancel this booking? The customer gets an email, if we have an address.",
        danger=True,
    )
    def cancel(self, request, obj):
        try:
            done = book.cancel(obj)
        except book.TooLate:
            self.message_user(request, f"{obj.name}: somebody was faster.", messages.ERROR)
            return
        self.log_change(request, done, "Cancelled.")
        self.message_user(request, f"{done.name}: Cancelled.")

    @action(description="Back to booked", permissions=["put_back"])
    def put_back(self, request, obj):
        statuses = [Status.ARRIVED, Status.DONE, Status.MISSED, Status.CANCELLED]
        return self.go(request, obj, Status.BOOKED, *statuses)

    def has_stop_links_permission(self, request, obj=None):
        return self.may(request, obj, "cancel_booking", *Status)

    @action(
        description="Stop private links",
        permissions=["stop_links"],
        confirm="Every link to this booking stops working at once, also on pages that are open. "
        "The customer can ask for a new one.",
    )
    def stop_links(self, request, obj):
        access.stop_links(obj, request.user)
        self.log_change(request, obj, "Private links stopped.")
        self.message_user(request, f"{obj.name}: no link works any more.")


@admin.register(AccessEntry)
class AccessEntryAdmin(admin.ModelAdmin):
    """To read only."""

    icon = "eye"
    list_display = ["at", "what", "booking", "user"]
    list_filter = ["what"]
    list_select_related = ["booking", "user"]
    date_hierarchy = "at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
