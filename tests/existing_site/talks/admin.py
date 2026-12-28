from django.contrib import admin

from .models import Booking, Talk


@admin.register(Talk)
class TalkAdmin(admin.ModelAdmin):
    list_display = ["title", "seats", "is_public"]


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ["name", "talk"]
