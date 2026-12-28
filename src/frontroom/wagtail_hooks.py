from django.urls import reverse
from wagtail import hooks
from wagtail.admin.menu import MenuItem

from .conf import setting


class DataItem(MenuItem):
    """The way to Backroom, for those who may use it."""

    def is_shown(self, request):
        return request.user.is_active and request.user.is_staff


@hooks.register("register_admin_menu_item")
def data():
    return DataItem(
        setting("DATA_LABEL"),
        reverse("admin:index"),
        name="data",
        icon_name="table",
        order=150,
    )
