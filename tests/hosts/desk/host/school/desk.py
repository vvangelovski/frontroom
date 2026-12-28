from django.contrib.admin import AdminSite


class Desk(AdminSite):
    """A second admin, for people at the door. They have no *staff status*."""

    site_header = "The desk"

    def has_permission(self, request):
        user = request.user
        return user.is_active and user.groups.filter(name="Desk").exists()


desk = Desk(name="desk")
