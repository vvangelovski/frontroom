from backroom.actions import action
from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db import models
from django.shortcuts import get_object_or_404, render
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html

from . import orders
from .models import (
    Batch,
    Country,
    Ingredient,
    Notice,
    Order,
    OrderLine,
    Product,
    Rate,
    RecipeLine,
    Refund,
    Zone,
)
from .stock import offers


class DoesIt:
    """For buttons: runs one of the functions in orders.py, writes it down, and says how it went."""

    def do(self, request, obj, function, done, **more):
        try:
            result = function(obj, **more)
        except orders.NotNow as problem:
            self.message_user(request, str(problem), messages.ERROR)
            return None
        self.log_change(request, result, done)
        self.message_user(request, f"{result}: {done}")
        return result


@admin.register(Ingredient)
class IngredientAdmin(admin.ModelAdmin):
    icon = "sprout"
    list_display = ["name", "allergen"]
    list_filter = ["allergen"]
    search_fields = ["name"]


class RecipeInline(admin.TabularInline):
    model = RecipeLine
    extra = 0
    autocomplete_fields = ["ingredient"]


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    icon = "tag"
    list_display = ["name", "heat", "price", "on_offer", "waiting", "is_listed"]
    list_filter = ["is_listed", "heat"]
    search_fields = ["name", "about"]
    prepopulated_fields = {"slug": ["name"]}
    readonly_fields = ["label"]
    inlines = [RecipeInline]
    status_labels = {
        "on_offer": {
            "On sale": "success",
            "In advance": "info",
            "Coming": "warning",
            "Sold out": "danger",
        }
    }
    fieldsets = [
        (None, {"fields": ["name", "slug", "about", "heat", "colour", "is_listed"]}),
        ("Selling", {"fields": ["price", "most", "takes_text", "ml", "grams"]}),
        ("Label", {"fields": ["kind", "may_contain", "storage", "label"]}),
        (
            "Nutrition for 100 ml",
            {
                "fields": list(Product.NUTRITION),
                "classes": ["collapse"],
                "description": "All of it or nothing. Small makers who sell directly may not need it: ask your "
                "food authority.",
            },
        ),
    ]
    KINDS = {"now": "On sale", "advance": "In advance", "soon": "Coming", "gone": "Sold out"}

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(waits=models.Count("notices"))

    def get_changelist_instance(self, request):
        """One query for the offers of a whole page."""
        page = super().get_changelist_instance(request)
        found = {product.pk: offer for product, offer in offers(list(page.result_list)).items()}
        for product in page.result_list:
            product.offer = found[product.pk]
        return page

    @admin.display(description="Now")
    def on_offer(self, product):
        offer = getattr(product, "offer", None) or offers([product])[product]
        return self.KINDS[offer.kind]

    @admin.display(description="Asked to be told", ordering="waits")
    def waiting(self, product):
        return product.waits

    @admin.display(description="As it is now")
    def label(self, product):
        """Open it in a tab of its own, to print it."""
        if not product.pk:
            return "Save it first."
        address = reverse("admin:shop_product_label", args=[product.pk])
        return format_html('<a href="{}" target="_blank" rel="noopener">See the label</a>', address)

    def view_on_site(self, product):
        return product.get_absolute_url() if product.is_listed else None

    def get_urls(self):
        view = self.admin_site.admin_view(self.label_view)
        return [
            path("<int:pk>/label/", view, name="shop_product_label"),
            *super().get_urls(),
        ]

    def label_view(self, request, pk):
        product = get_object_or_404(self.get_queryset(request), pk=pk)
        if not self.has_view_permission(request, product):
            raise PermissionDenied
        return render(
            request,
            "shop/labels.html",
            {"label": product.label(), "count": [""], "address": settings.SHOP_ADDRESS},
        )


class BatchForm(forms.ModelForm):
    def clean(self):
        cleaned = super().clean()
        if not self.instance.pk:
            return cleaned
        # Before the check, so that nobody can buy between the check and the save.
        taken = orders.lock(pk=self.instance.pk).get().taken
        if self.instance.status == Batch.Status.ON_SALE:
            if (cleaned.get("made") or 0) - (cleaned.get("kept_back") or 0) < taken:
                self.add_error("made", f"{taken} are sold already. There can’t be fewer to sell.")
            if not cleaned.get("best_before"):
                self.add_error("best_before", "It’s on sale, so it needs one.")
        elif (
            self.instance.status == Batch.Status.PLANNED
            and (cleaned.get("in_advance") or 0) < taken
        ):
            self.add_error("in_advance", f"{taken} are ordered already.")
        return cleaned


@admin.register(Batch)
class BatchAdmin(DoesIt, admin.ModelAdmin):
    icon = "package"
    form = BatchForm
    list_display = ["number", "product", "status", "due", "sold", "remaining", "best_before"]
    list_filter = ["status", "product"]
    list_select_related = ["product"]
    list_display_links = ["number", "product"]
    search_fields = ["number", "product__name"]
    date_hierarchy = "due"
    readonly_fields = ["status", "who", "labels"]
    fieldsets = [
        (None, {"fields": ["number", "product", "status", "due", "is_announced", "in_advance"]}),
        ("Once it’s bottled", {"fields": ["made", "kept_back", "best_before", "labels"]}),
        ("Orders", {"fields": ["who", "note"]}),
    ]
    status_labels = {"status": {"planned": "info", "on_sale": "success", "pulled": "danger"}}
    object_actions = ["sell", "tell", "pull"]

    def get_queryset(self, request):
        return super().get_queryset(request).with_taken()

    def get_readonly_fields(self, request, obj=None):
        found = super().get_readonly_fields(request, obj)
        # Somebody bought this product, or has the number on a bottle.
        if obj and (obj.status != Batch.Status.PLANNED or obj.lines.exists()):
            return [*found, "product", "number"]
        return found

    def save_model(self, request, batch, form, change):
        super().save_model(request, batch, form, change)
        is_moved = change and "due" in form.changed_data and batch.status == Batch.Status.PLANNED
        if is_moved and (count := self.waiting(batch).count()):
            self.message_user(
                request,
                f"{count} paid order{'s wait' if count > 1 else ' waits'} for this batch. If they should "
                "know about the new date, press “Email the new date”.",
                messages.WARNING,
            )

    def waiting(self, batch):
        return Order.objects.filter(status="paid", lines__batch=batch).distinct()

    @admin.display(description="Sold or ordered", ordering="taken")
    def sold(self, batch):
        return batch.taken

    @admin.display(description="Left")
    def remaining(self, batch):
        return batch.left

    @admin.display(description="Who got it")
    def who(self, batch):
        if not batch.pk:
            return "Nobody yet."
        address = f"{reverse('admin:shop_order_changelist')}?lines__batch__id__exact={batch.pk}"
        return format_html('<a href="{}">All orders with bottles of this batch</a>', address)

    @admin.display(description="Labels")
    def labels(self, batch):
        if not batch.pk or not batch.best_before:
            return "Fill in the best before date and save, then you can print them."
        address = reverse("admin:shop_batch_labels", args=[batch.pk])
        return format_html('<a href="{}" target="_blank" rel="noopener">Print labels</a>', address)

    def get_urls(self):
        view = self.admin_site.admin_view(self.labels_view)
        return [path("<int:pk>/labels/", view, name="shop_batch_labels"), *super().get_urls()]

    def labels_view(self, request, pk):
        """A sheet of them, with those for people who had their name put on it first."""
        batch = get_object_or_404(self.get_queryset(request).select_related("product"), pk=pk)
        if not self.has_view_permission(request, batch):
            raise PermissionDenied
        names = []
        lines = OrderLine.objects.filter(batch=batch, order__status="paid").exclude(text="")
        for line in lines:
            names += [line.text] * line.quantity
        context = {
            "label": batch.label(),
            "address": settings.SHOP_ADDRESS,
            "batch": batch,
            "count": names + [""] * max(8 - len(names), 0),
        }
        return render(request, "shop/labels.html", context)

    # The buttons. Without a batch, Backroom asks whether one shows at all.

    def may(self, request, batch, status):
        return request.user.has_perm("shop.sell_batch") and (
            batch is None or batch.status == status
        )

    def has_sell_permission(self, request, obj=None):
        return self.may(request, obj, Batch.Status.PLANNED)

    def has_pull_permission(self, request, obj=None):
        return self.may(request, obj, Batch.Status.ON_SALE)

    def has_tell_permission(self, request, obj=None):
        return self.has_sell_permission(request, obj) and (
            obj is None or self.waiting(obj).exists()
        )

    @action(description="Put on sale", permissions=["sell"], primary=True)
    def sell(self, request, obj):
        batch = self.do(request, obj, orders.put_on_sale, "On sale.")
        if batch and (count := batch.product.notices.count()):
            self.message_user(
                request,
                f"Emails about it go to {count} address{'es' if count > 1 else ''}, the next time shop_chores runs.",
            )

    @action(
        description="Email the new date",
        permissions=["tell"],
        confirm="Send an email with the date of this batch to everyone who paid and waits for it?",
    )
    def tell(self, request, obj):
        count = self.waiting(obj).update(owes_news=True)
        self.log_change(request, obj, "Emails about the date.")
        self.message_user(
            request,
            f"Emails go to {count} customer{'s' if count != 1 else ''}, the next time shop_chores runs.",
        )

    @action(
        description="Pull from sale",
        permissions=["pull"],
        confirm="Stop selling this batch, and hold back every order with it that isn’t sent? This can’t be undone.",
        danger=True,
    )
    def pull(self, request, obj):
        if self.do(request, obj, orders.pull, "Pulled."):
            self.message_user(
                request,
                "“Who got it” below has everyone you may have to write to.",
                messages.WARNING,
            )


class WhatToDo(admin.SimpleListFilter):
    title = "what to do"
    parameter_name = "do"

    def lookups(self, request, model_admin):
        return [
            ("pack", "Pack and send"),
            ("wait", "Waits for a batch"),
            ("cancel", "Cancel, the batch was pulled"),
            ("refund", "Money that’s still owed"),
        ]

    def queryset(self, request, found):
        match self.value():
            case "pack":
                return found.to_pack().order_by("paid")
            case "wait":
                return found.waiting()
            case "cancel":
                return found.held_up()
            case "refund":
                owed = Refund.objects.filter(done=None, order=models.OuterRef("pk"))
                return found.filter(models.Exists(owed))
        return found


class ReadOnlyInline(admin.TabularInline):
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class LineInline(ReadOnlyInline):
    model = OrderLine
    fields = readonly_fields = ["quantity", "product", "text", "batch", "price"]


class RefundInline(ReadOnlyInline):
    model = Refund
    fields = readonly_fields = ["amount", "reason", "created", "done"]


class SendForm(forms.Form):
    tracking = forms.CharField(
        label="Tracking number", required=False, max_length=80, help_text="It’s in the email. Leave it empty if there’s none."
    )  # fmt: skip


@admin.register(Order)
class OrderAdmin(DoesIt, admin.ModelAdmin):
    icon = "shopping-cart"
    list_display = ["order_number", "name", "contents", "state", "destination", "total", "created"]
    list_filter = [
        WhatToDo,
        "status",
        "is_pickup",
        ("lines__batch", admin.RelatedOnlyFieldListFilter),
    ]
    list_select_related = ["country"]
    search_fields = ["name", "email", "code", "payment"]
    search_help_text = "Name, email, or a number such as MP-1042"
    date_hierarchy = "created"
    inlines = [LineInline, RefundInline]
    unrecorded_fields = [
        "name",
        "email",
        "phone",
        "street",
        "more",
        "postcode",
        "city",
        "wish",
        "note",
    ]
    readonly_fields = [
        "order_number", "state", "is_pickup", "country", "wish", "shipping", "total",
        "created", "paid", "sent", "slip",
    ]  # fmt: skip
    fieldsets = [
        (None, {"fields": ["order_number", "state", "slip", "wish", "note"]}),
        (
            "Where to",
            {"fields": ["name", "is_pickup", "street", "more", "postcode", "city", "country", "email", "phone", "tracking"]},
        ),
        ("Money", {"fields": ["shipping", "total", "created", "paid", "sent"]}),
    ]  # fmt: skip
    status_labels = {
        "state": {
            "To pack": "warning",
            "Waits for a batch": "info",
            "Batch was pulled": "danger",
            "Sent": "success",
        }
    }
    row_actions = ["send"]
    object_actions = ["send", "cancel", "refund"]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("lines__product", "lines__batch")

    def get_search_results(self, request, queryset, term):
        """MP-1042 as people quote it. The number isn't in the database as such."""
        found, twice = super().get_search_results(request, queryset, term)
        digits = term.strip().upper().removeprefix("MP-")
        if digits.isascii() and digits.isdigit() and len(digits) < 12:
            found |= queryset.filter(pk=int(digits) - 1000)
        return found, twice

    def has_add_permission(self, request):
        return False  # They come from the website.

    def has_delete_permission(self, request, obj=None):
        return False  # Who got which batch has to stay known. shop_chores deletes the unpaid ones.

    @admin.display(description="Order", ordering="pk")
    def order_number(self, order):
        return order.number

    @admin.display(description="In it")
    def contents(self, order):
        return ", ".join(str(line) for line in order.lines.all())

    @admin.display(description="Status", ordering="status")
    def state(self, order):
        if order.status != Order.Status.PAID:
            return order.get_status_display()
        if order.is_pulled:
            return "Batch was pulled"
        return "Waits for a batch" if order.planned else "To pack"

    @admin.display(description="Goes to")
    def destination(self, order):
        return "Picks it up" if order.is_pickup else f"{order.city}, {order.country}"

    @admin.display(description="Packing slip")
    def slip(self, order):
        address = reverse("admin:shop_order_slip", args=[order.pk])
        return format_html('<a href="{}" target="_blank" rel="noopener">Print it</a>', address)

    def view_on_site(self, order):
        return order.get_absolute_url()

    def get_urls(self):
        view = self.admin_site.admin_view(self.slip_view)
        return [path("<int:pk>/slip/", view, name="shop_order_slip"), *super().get_urls()]

    def slip_view(self, request, pk):
        order = get_object_or_404(self.get_queryset(request), pk=pk)
        if not self.has_view_permission(request, order):
            raise PermissionDenied
        return render(request, "shop/slip.html", {"order": order, "address": settings.SHOP_ADDRESS})

    # The buttons

    def has_send_permission(self, request, obj=None):
        return request.user.has_perm("shop.send_order") and (
            obj is None or self.state(obj) == "To pack"
        )

    def has_cancel_permission(self, request, obj=None):
        return request.user.has_perm("shop.refund_order") and (
            obj is None or obj.status == Order.Status.PAID
        )

    def has_refund_permission(self, request, obj=None):
        return request.user.has_perm("shop.refund_order") and (
            obj is None or obj.status == Order.Status.SENT
        )

    @action(description="Mark as sent", permissions=["send"], primary=True)
    def send(self, request, obj):
        """Asks for the tracking number. The form comes back to this same method."""
        if obj.is_pickup:
            self.do(request, obj, orders.send, "Ready to collect.")
            return None
        form = SendForm(
            request.POST if "tracking" in request.POST else None, initial={"tracking": obj.tracking}
        )
        if form.is_valid():
            self.do(request, obj, orders.send, "Sent.", tracking=form.cleaned_data["tracking"])
            return None
        context = {"title": f"Send {obj.number}", "form": form, "order": obj}
        # Turbo shows the answer to a form only if it's a redirect or a mistake.
        return TemplateResponse(request, "shop/send.html", context, status=422)

    @action(
        description="Cancel and refund",
        permissions=["cancel"],
        confirm="Cancel this order and give all the money back? The bottles can be sold again.",
        danger=True,
    )
    def cancel(self, request, obj):
        self.do(request, obj, orders.cancel, "Cancelled.")

    @action(
        description="Refund",
        permissions=["refund"],
        confirm="Give all the money back? The bottles count as gone.",
        danger=True,
    )
    def refund(self, request, obj):
        self.do(request, obj, orders.refund, "Refunded.")


@admin.register(Notice)
class NoticeAdmin(admin.ModelAdmin):
    icon = "mail"
    list_display = ["product", "email", "created"]
    list_filter = ["product"]
    list_select_related = ["product"]
    search_fields = ["email"]
    unrecorded_fields = ["email"]


class CountryInline(admin.TabularInline):
    model = Country
    extra = 0


class RateInline(admin.TabularInline):
    model = Rate
    extra = 0


@admin.register(Zone)
class ZoneAdmin(admin.ModelAdmin):
    icon = "truck"
    list_display = ["name", "takes", "free_from"]
    inlines = [RateInline, CountryInline]
