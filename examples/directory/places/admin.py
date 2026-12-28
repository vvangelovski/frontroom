from backroom.actions import action
from django.contrib import admin
from django.db.models import Count

from frontroom.admin import OwnedAdmin

from .models import Kind, Place


@admin.register(Kind)
class KindAdmin(admin.ModelAdmin):
    icon = "tags"
    list_display = ["name", "count"]
    search_fields = ["name"]
    prepopulated_fields = {"slug": ["name"]}

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(found=Count("places"))

    @admin.display(description="Places", ordering="found")
    def count(self, kind):
        return kind.found


@admin.register(Place)
class PlaceAdmin(OwnedAdmin, admin.ModelAdmin):
    """Editors look after everything. Owners change what's in their own entry."""

    sees_all = "places.publish_place"
    icon = "wrench"
    list_display = ["name", "area", "status", "owner", "created"]
    list_filter = ["status", "kinds", "area"]
    list_select_related = ["owner"]
    search_fields = ["name", "summary", "street"]
    prepopulated_fields = {"slug": ["name"]}
    autocomplete_fields = ["owner", "kinds"]
    readonly_fields = ["status", "sent_by"]
    status_labels = {
        "status": {"submitted": "warning", "published": "success", "hidden": "neutral"}
    }
    row_actions = object_actions = ["publish", "hide"]
    fieldsets = [
        (None, {"fields": ["name", "status", "kinds", "summary", "description"]}),
        ("Find it", {"fields": ["street", "area", "latitude", "longitude", "hours"]}),
        ("Contact", {"fields": ["phone", "email", "website"]}),
        ("For the editors", {"fields": ["slug", "owner", "sent_by"]}),
    ]

    def get_fieldsets(self, request, obj=None):
        found = super().get_fieldsets(request, obj)
        return found if self.may_see_all(request) else found[:-1]

    def get_prepopulated_fields(self, request, obj=None):
        return self.prepopulated_fields if self.may_see_all(request) else {}

    def get_list_display(self, request):
        return self.list_display if self.may_see_all(request) else ["name", "area", "status"]

    def get_list_filter(self, request):
        return self.list_filter if self.may_see_all(request) else []

    def view_on_site(self, place):
        if place.status == Place.Status.PUBLISHED:
            return place.get_absolute_url()
        return None

    def has_publish_permission(self, request, obj=None):
        is_new = obj is None or obj.status != Place.Status.PUBLISHED
        return is_new and self.may_see_all(request)

    def has_hide_permission(self, request, obj=None):
        is_shown = obj is None or obj.status != Place.Status.HIDDEN
        return is_shown and self.may_see_all(request)

    def move_to(self, request, place, status, message):
        place.status = status
        place.save()
        self.log_change(request, place, message)
        self.message_user(request, f"{place}: {message}")

    @action(description="Publish", permissions=["publish"])
    def publish(self, request, place):
        self.move_to(request, place, Place.Status.PUBLISHED, "Published.")

    @action(description="Hide", permissions=["hide"])
    def hide(self, request, place):
        self.move_to(request, place, Place.Status.HIDDEN, "Hidden from the website.")
