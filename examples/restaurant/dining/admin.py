from backroom.actions import action
from django.contrib import admin, messages
from django.urls import reverse
from django.utils.formats import date_format
from django.utils.timezone import localtime

from frontroom.admin import OwnedAdmin

from . import service
from .models import Branch, Dish, Hours, MenuItem, Order, OrderLine, Section, Sitting, Table
from .money import money


class BranchOwned(OwnedAdmin):
    """People see what belongs to the restaurants they work in. Head office sees everything."""

    owner_path = "branch__staff"
    sees_all = "dining.all_branches"

    def get_list_filter(self, request):
        found = super().get_list_filter(request)
        if self.may_see_all(request):
            return found
        # With one restaurant there's nothing to choose, and the choices would name the others.
        return [name for name in found if name not in ("branch", "table__branch")]

    def attempt(self, request, work, done):
        """Runs one step of the service, and says what came of it."""
        try:
            work()
        except service.Problem as problem:
            self.message_user(request, str(problem), messages.ERROR)
        else:
            self.message_user(request, done)


class ReadOnly:
    """For what service writes. It changes by buttons, never in a form."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class HoursInline(admin.TabularInline):
    model = Hours
    extra = 0


class TableInline(admin.TabularInline):
    """So that a new restaurant gets all its tables on one page."""

    model = Table
    fields = ["name", "seats"]
    extra = 0


@admin.register(Branch)
class BranchAdmin(BranchOwned, admin.ModelAdmin):
    icon = "store"
    owner_path = "staff"
    list_display = ["name", "address", "is_listed", "takes_pickup", "pickup_minutes"]
    search_fields = ["name", "address"]
    prepopulated_fields = {"slug": ["name"]}
    autocomplete_fields = ["staff"]
    inlines = [HoursInline, TableInline]
    list_filter = ["is_listed", "takes_pickup"]
    object_actions = ["fill_menu"]
    fieldsets = [
        (None, {"fields": ["name", "slug", "about", "address", "phone", "is_listed"]}),
        ("Pickup orders", {"fields": ["takes_pickup", "pickup_minutes"]}),
        ("People", {"fields": ["staff"]}),
    ]

    def get_fieldsets(self, request, obj=None):
        if self.may_see_all(request):
            return self.fieldsets
        return self.fieldsets[:2]

    def get_readonly_fields(self, request, obj=None):
        if self.may_see_all(request):
            return []
        return self.fieldsets[0][1]["fields"]

    def get_prepopulated_fields(self, request, obj=None):
        return self.prepopulated_fields if self.may_see_all(request) else {}

    def view_on_site(self, branch):
        return branch.get_absolute_url() if branch.is_listed else None

    def has_fill_menu_permission(self, request, obj=None):
        return request.user.has_perm("dining.add_menuitem") and (
            obj is None or service.missing_dishes(obj).exists()
        )

    @action(description="Add all missing dishes", permissions=["fill_menu"])
    def fill_menu(self, request, branch):
        """For a new restaurant. What it doesn't have is quicker to take away than to add."""
        added = service.fill_menu(branch)
        self.log_change(request, branch, f"Added {added} dishes to the menu.")
        self.message_user(request, f"{branch} has {added} more dishes on its menu.")


@admin.register(Section)
class SectionAdmin(admin.ModelAdmin):
    icon = "list"
    list_display = ["name", "position"]
    list_editable = ["position"]
    prepopulated_fields = {"slug": ["name"]}


class PlacesInline(admin.TabularInline):
    model = MenuItem
    extra = 0
    verbose_name = "restaurant that has it"
    verbose_name_plural = "restaurants that have it"


@admin.register(Dish)
class DishAdmin(admin.ModelAdmin):
    icon = "utensils"
    list_display = ["name", "section", "price", "diet", "is_hot", "is_favourite", "is_listed"]
    list_filter = ["section", "diet", "is_listed", "places__branch"]
    list_select_related = ["section"]
    search_fields = ["name", "about", "contains"]
    inlines = [PlacesInline]


@admin.register(MenuItem)
class MenuItemAdmin(BranchOwned, admin.ModelAdmin):
    icon = "clipboard-list"
    list_display = ["dish", "section", "branch", "price", "is_sold_out"]
    list_filter = ["branch", "is_sold_out", "dish__section"]
    list_select_related = ["dish__section", "branch"]
    search_fields = ["dish__name"]
    autocomplete_fields = ["dish"]
    readonly_fields = ["is_sold_out"]
    row_actions = object_actions = ["sell_out", "bring_back"]

    @admin.display(ordering="dish__section__position")
    def section(self, item):
        return item.dish.section

    @admin.display(description="price")
    def price(self, item):
        if item.own_price is None:
            return money(item.dish.price)
        return f"{money(item.own_price)}, only here"

    def has_sell_out_permission(self, request, obj=None):
        may = request.user.has_perm("dining.sell_out_menuitem")
        return may and (obj is None or not obj.is_sold_out)

    def has_bring_back_permission(self, request, obj=None):
        may = request.user.has_perm("dining.sell_out_menuitem")
        return may and (obj is None or obj.is_sold_out)

    @action(description="Sold out", permissions=["sell_out"])
    def sell_out(self, request, item):
        self.attempt(
            request,
            lambda: service.set_sold_out(item, True, request.user),
            f"{item} is sold out. Guests see it at once.",
        )

    @action(description="Back on", permissions=["bring_back"])
    def bring_back(self, request, item):
        self.attempt(
            request,
            lambda: service.set_sold_out(item, False, request.user),
            f"{item} is back on the menu.",
        )


@admin.register(Table)
class TableAdmin(BranchOwned, admin.ModelAdmin):
    icon = "table-2"
    list_display = ["name", "branch", "seats"]
    list_filter = ["branch"]
    list_select_related = ["branch"]
    search_fields = ["name"]
    object_actions = ["renew"]

    def get_list_links(self, request):
        links = super().get_list_links(request)
        if not request.user.has_perm("dining.serve_table"):
            return links
        return [*links, ("QR cards", reverse("choose_cards"))]

    def get_object_links(self, request, obj):
        return [
            *super().get_object_links(request, obj),
            ("What guests see", obj.get_absolute_url()),
        ]

    def view_on_site(self, table):
        return None

    @action(
        description="New QR code",
        confirm="The card on this table stops working. Print a new one after this.",
        danger=True,
    )
    def renew(self, request, table):
        service.new_code(table)
        self.log_change(request, table, "New QR code.")
        self.message_user(request, f"{table} has a new code. Print its card now.")


class LineInline(ReadOnly, admin.TabularInline):
    model = OrderLine
    fields = ["name", "quantity", "price", "remark"]
    extra = 0


@admin.register(Order)
class OrderAdmin(ReadOnly, BranchOwned, admin.ModelAdmin):
    icon = "receipt"
    list_display = ["number", "branch", "where", "status", "total", "created"]
    list_filter = ["status", "branch", "day"]
    list_select_related = ["branch", "sitting__table"]
    search_fields = ["=number", "name", "phone"]
    date_hierarchy = "day"
    fields = [
        ("number", "day"), "branch", "where", "status", "total",
        ("name", "phone"), "pickup_at", "created", "ready", "done",
    ]  # fmt: skip
    inlines = [LineInline]
    object_actions = ["cancel"]
    status_labels = {
        "status": {
            "new": "warning",
            "cooking": "info",
            "ready": "success",
            "done": "neutral",
            "cancelled": "danger",
        }
    }

    def get_queryset(self, request):
        return super().get_queryset(request).with_total()

    @admin.display(description="where", ordering="sitting__table__name")
    def where(self, order):
        return order.place

    @admin.display(description="total", ordering="total")
    def total(self, order):
        return money(order.total)

    def view_on_site(self, order):
        return None

    def has_cancel_permission(self, request, obj=None):
        return request.user.has_perm("dining.cancel_order") and (obj is None or obj.is_open)

    @action(
        description="Cancel",
        permissions=["cancel"],
        confirm="The guest sees that it’s cancelled, and the kitchen stops.",
        danger=True,
    )
    def cancel(self, request, order):
        self.attempt(
            request,
            lambda: service.move_order(order, Order.Status.CANCELLED, request.user),
            f"{order} is cancelled.",
        )


@admin.register(Sitting)
class SittingAdmin(ReadOnly, BranchOwned, admin.ModelAdmin):
    icon = "users"
    owner_path = "table__branch__staff"
    list_display = ["table", "opened", "until", "bill"]
    list_filter = ["table__branch"]
    list_select_related = ["table__branch"]
    search_fields = ["table__name"]
    date_hierarchy = "opened"
    fields = ["table", "opened", "opened_by", "closed", "closed_by", "bill"]

    def get_queryset(self, request):
        return super().get_queryset(request).with_bill()

    @admin.display(description="paid and closed", ordering="closed")
    def until(self, sitting):
        if sitting.closed:
            return date_format(localtime(sitting.closed), "H:i")
        return "Still here"

    @admin.display(description="bill", ordering="bill")
    def bill(self, sitting):
        return money(sitting.bill)
