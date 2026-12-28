from django.contrib import admin

from frontroom.admin import OwnedAdmin

from .models import Booking, Talk


class SpeakersOwn(OwnedAdmin):
    """Speakers see their own talks, and who booked them."""

    sees_all = "talks.see_every_talk"


@admin.register(Talk)
class TalkAdmin(SpeakersOwn, admin.ModelAdmin):
    owner_path = "speaker"
    list_display = ["title", "seats", "is_public"]
    actions = ["hide"]

    @admin.action(description="Take off the website", permissions=["change"])
    def hide(self, request, talks):
        talks.update(is_public=False)

    # What OwnedAdmin leaves to the application: who owns a new record, and who may change that.

    def get_exclude(self, request, obj=None):
        return [] if self.may_see_all(request) else ["speaker"]

    def save_model(self, request, talk, form, change):
        if not change and not self.may_see_all(request):
            talk.speaker = request.user
        super().save_model(request, talk, form, change)


@admin.register(Booking)
class BookingAdmin(SpeakersOwn, admin.ModelAdmin):
    # The talks to choose from are limited because TalkAdmin is an OwnedAdmin too.
    owner_path = "talk__speaker"
    list_display = ["name", "talk"]
