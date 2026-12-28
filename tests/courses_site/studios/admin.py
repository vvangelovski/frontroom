from django.contrib import admin

from frontroom.admin import OwnedAdmin

from .models import Room, School, Session, Workshop


class SchoolRecords(OwnedAdmin):
    sees_all = "studios.see_everything"


@admin.register(School)
class SchoolAdmin(SchoolRecords, admin.ModelAdmin):
    owner_path = "members"
    search_fields = ["name"]


@admin.register(Room)
class RoomAdmin(SchoolRecords, admin.ModelAdmin):
    search_fields = ["name"]

    def get_exclude(self, request, obj=None):
        return [] if self.may_see_all(request) else ["owner"]

    def save_model(self, request, room, form, change):
        if not change and not self.may_see_all(request):
            room.owner = request.user
        super().save_model(request, room, form, change)


class SessionInline(SchoolRecords, admin.TabularInline):
    model = Session
    owner_path = "workshop__school__members"
    extra = 0


@admin.register(Workshop)
class WorkshopAdmin(SchoolRecords, admin.ModelAdmin):
    owner_path = "school__members"
    inlines = [SessionInline]

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "rooms":
            kwargs["queryset"] = self.admin_site._registry[Room].get_queryset(request)
        return super().formfield_for_manytomany(db_field, request, **kwargs)
