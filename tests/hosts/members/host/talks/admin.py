from django.contrib import admin

from .models import Booking, Talk


def sees_all(request):
    return request.user.has_perm("talks.see_every_talk")


class SpeakersOwn:
    """Speakers see their own talks, and who booked them."""

    speaker_path = "speaker"

    def get_queryset(self, request):
        found = super().get_queryset(request)
        if sees_all(request):
            return found
        return found.filter(**{self.speaker_path: request.user})

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "talk" and not sees_all(request):
            kwargs["queryset"] = Talk.objects.filter(speaker=request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Talk)
class TalkAdmin(SpeakersOwn, admin.ModelAdmin):
    list_display = ["title", "seats", "is_public"]
    actions = ["hide"]

    @admin.action(description="Take off the website", permissions=["change"])
    def hide(self, request, talks):
        talks.update(is_public=False)

    def get_exclude(self, request, obj=None):
        return [] if sees_all(request) else ["speaker"]

    def save_model(self, request, talk, form, change):
        if not change and not sees_all(request):
            talk.speaker = request.user
        super().save_model(request, talk, form, change)


@admin.register(Booking)
class BookingAdmin(SpeakersOwn, admin.ModelAdmin):
    list_display = ["name", "talk"]
    speaker_path = "talk__speaker"
