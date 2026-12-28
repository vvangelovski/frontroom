from django.contrib import admin
from django.http import HttpResponse
from django.urls import path

from school.desk import desk

from .models import Booking, Talk


@admin.register(Talk)
@admin.register(Talk, site=desk)
class TalkAdmin(admin.ModelAdmin):
    list_display = ["title", "seats", "is_public"]


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    """What a school adds in a few years."""

    list_display = ["name", "talk", "is_there"]
    readonly_fields = ["code", "is_there"]
    actions = ["welcome"]

    def get_queryset(self, request):
        """What's over is only for whoever runs the site."""
        found = super().get_queryset(request)
        return found if request.user.is_superuser else found.filter(talk__is_over=False)

    def has_change_permission(self, request, obj=None):
        """Nobody changes a booking of a guest who's there."""
        return super().has_change_permission(request, obj) and not (obj and obj.is_there)

    def has_welcome_permission(self, request):
        return request.user.has_perm("talks.welcome_guest")

    @admin.action(description="They're here", permissions=["welcome"])
    def welcome(self, request, bookings):
        self.message_user(request, f"{bookings.update(is_there=True)} are here.")

    def get_urls(self):
        view = self.admin_site.admin_view(self.names)
        return [path("names/", view, name="talks_booking_names"), *super().get_urls()]

    def names(self, request):
        """For the door, on paper. Has the rules of the list."""
        if not self.has_view_permission(request):
            return HttpResponse(status=403)
        names = self.get_queryset(request).values_list("name", flat=True)
        return HttpResponse("\n".join(names), content_type="text/plain")
