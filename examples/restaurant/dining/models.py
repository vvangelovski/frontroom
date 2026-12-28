from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Coalesce
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import get_random_string

# Without letters and digits that look alike, for somebody who has to type it.
READABLE = "abcdefghjkmnpqrstuvwxyz23456789"
PRICE = {"max_digits": 8, "decimal_places": 2, "validators": [MinValueValidator(Decimal("0"))]}


def make_code():
    return get_random_string(20)


def make_table_code():
    return get_random_string(12, READABLE)


class BranchQuerySet(models.QuerySet):
    def public(self):
        """The restaurants that guests may see."""
        return self.filter(is_listed=True)

    def for_staff(self, user):
        """The restaurants that somebody works in."""
        if not user.is_active:
            return self.none()
        if user.has_perm("dining.all_branches"):
            return self
        return self.filter(staff=user)


class Branch(models.Model):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=60, unique=True)
    about = models.CharField(max_length=200, blank=True)
    address = models.CharField(max_length=200)
    phone = models.CharField(max_length=30, blank=True)
    is_listed = models.BooleanField("on the website", default=True)
    takes_pickup = models.BooleanField(
        "takes pickup orders",
        default=True,
        help_text="Turn this off when the kitchen can't keep up. Opening hours count too.",
    )
    pickup_minutes = models.PositiveSmallIntegerField(
        "minutes for a pickup order",
        default=25,
        validators=[MinValueValidator(5), MaxValueValidator(180)],
    )
    staff = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="branches",
        help_text="Who works here. What they may do depends on their groups.",
    )

    objects = BranchQuerySet.as_manager()

    class Meta:
        verbose_name = "restaurant"
        ordering = ["name"]
        permissions = [("all_branches", "Can see and change every restaurant")]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("branch", args=[self.slug])

    def closes_at(self, now=None):
        """When it closes, or None if it isn't open now."""
        now = timezone.localtime(now)
        # Yesterday's hours can go on after midnight.
        for day in (now.date() - timedelta(days=1), now.date()):
            for hours in self.hours.all():
                if hours.weekday == day.weekday():
                    opens, closes = hours.on(day)
                    if opens <= now < closes:
                        return closes
        return None

    def takes_pickup_now(self, now=None):
        return self.takes_pickup and self.closes_at(now) is not None

    def pickup_times(self, now=None):
        """Every quarter of an hour that somebody can choose, for the next six hours."""
        now = timezone.localtime(now)
        closes = self.closes_at(now)
        if not self.takes_pickup or closes is None:
            return []
        first = now + timedelta(minutes=self.pickup_minutes)
        first = first.replace(second=0, microsecond=0)
        first += timedelta(minutes=-first.minute % 15 or 15)
        return [at for at in (first + timedelta(minutes=15 * n) for n in range(24)) if at <= closes]


class Hours(models.Model):
    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Monday"
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    branch = models.ForeignKey(
        Branch, models.CASCADE, related_name="hours", verbose_name="restaurant"
    )
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    opens = models.TimeField(default=time(11))
    closes = models.TimeField(
        default=time(23),
        help_text="Earlier than it opens means after midnight. The same means day and night.",
    )

    class Meta:
        verbose_name = verbose_name_plural = "opening hours"
        ordering = ["weekday", "opens"]
        constraints = [
            models.UniqueConstraint(fields=["branch", "weekday", "opens"], name="hours_once")
        ]

    def __str__(self):
        if self.opens == self.closes:
            return f"{self.get_weekday_display()}, day and night"
        return f"{self.get_weekday_display()}, {self.opens:%H:%M} to {self.closes:%H:%M}"

    def on(self, day):
        until = day if self.closes > self.opens else day + timedelta(days=1)
        return (
            timezone.make_aware(datetime.combine(day, self.opens)),
            timezone.make_aware(datetime.combine(until, self.closes)),
        )


class Section(models.Model):
    name = models.CharField(max_length=60)
    slug = models.SlugField(max_length=60, unique=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "section of the menu"
        verbose_name_plural = "sections of the menu"
        ordering = ["position", "name"]

    def __str__(self):
        return self.name


class Dish(models.Model):
    class Diet(models.TextChoices):
        ANY = "", "Neither"
        VEGETARIAN = "vegetarian", "Vegetarian"
        VEGAN = "vegan", "Vegan"

    section = models.ForeignKey(Section, models.PROTECT, related_name="dishes")
    name = models.CharField(max_length=80)
    about = models.CharField("description", max_length=250, blank=True)
    price = models.DecimalField(**PRICE)
    contains = models.CharField(
        max_length=150, blank=True, help_text="Allergens, such as: milk, gluten, sesame."
    )
    diet = models.CharField(max_length=10, choices=Diet.choices, blank=True, default="")
    is_hot = models.BooleanField("spicy", default=False)
    is_favourite = models.BooleanField(
        "favourite", default=False, help_text="Shows on the first page of the website."
    )
    is_listed = models.BooleanField("on the menu", default=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name_plural = "dishes"
        ordering = ["section__position", "position", "name"]

    def __str__(self):
        return self.name


class MenuItemQuerySet(models.QuerySet):
    def public(self):
        """What guests may see. Sold-out dishes too, but they can't be ordered."""
        return (
            self.filter(dish__is_listed=True, branch__is_listed=True)
            .annotate(price_here=Coalesce("own_price", "dish__price"))
            .select_related("dish__section")
            .order_by(
                "dish__section__position", "dish__section__name", "dish__position", "dish__name"
            )
        )


class MenuItem(models.Model):
    branch = models.ForeignKey(
        Branch, models.CASCADE, related_name="menu", verbose_name="restaurant"
    )
    dish = models.ForeignKey(Dish, models.CASCADE, related_name="places")
    own_price = models.DecimalField(
        "price here", null=True, blank=True, help_text="Empty: the usual price.", **PRICE
    )
    is_sold_out = models.BooleanField("sold out", default=False)

    objects = MenuItemQuerySet.as_manager()

    class Meta:
        verbose_name = "dish at a restaurant"
        verbose_name_plural = "dishes at a restaurant"
        ordering = ["branch", "dish__section__position", "dish__position"]
        permissions = [("sell_out_menuitem", "Can mark dishes as sold out")]
        constraints = [
            models.UniqueConstraint(fields=["branch", "dish"], name="dish_once_per_branch")
        ]

    def __str__(self):
        return f"{self.dish} at {self.branch}"


class Table(models.Model):
    branch = models.ForeignKey(
        Branch, models.CASCADE, related_name="tables", verbose_name="restaurant"
    )
    name = models.CharField(max_length=20, help_text="Such as 7, or Garden 2.")
    seats = models.PositiveSmallIntegerField(default=4)
    code = models.CharField(max_length=20, unique=True, default=make_table_code, editable=False)

    class Meta:
        ordering = ["branch", "name"]
        permissions = [("serve_table", "Can open and close tables and answer calls")]
        constraints = [models.UniqueConstraint(fields=["branch", "name"], name="table_name_once")]

    def __str__(self):
        return f"{self.label}, {self.branch}"

    def get_absolute_url(self):
        return reverse("table", args=[self.code])

    @property
    def label(self):
        """ "Table 7", but only "Garden 2"."""
        return f"Table {self.name}" if self.name[:1].isdigit() else self.name


def sum_of_lines(**which):
    """
    What the lines of an order or a visit come to, without cancelled orders of a visit. A subquery,
    because a join would count lines twice as soon as something else is joined.
    """
    money = models.DecimalField(max_digits=10, decimal_places=2)
    lines = OrderLine.objects.filter(**which).order_by()
    if "order" not in which:
        lines = lines.exclude(order__status=Order.Status.CANCELLED)
    lines = (
        lines.values(*which)
        .annotate(sum=models.Sum(models.F("price") * models.F("quantity")))
        .values("sum")
    )
    return Coalesce(models.Subquery(lines, output_field=money), Decimal("0"), output_field=money)


class SittingQuerySet(models.QuerySet):
    def with_bill(self):
        return self.annotate(bill=sum_of_lines(order__sitting=models.OuterRef("pk")))


class Sitting(models.Model):
    table = models.ForeignKey(Table, models.PROTECT, related_name="sittings")
    opened = models.DateTimeField(default=timezone.now)
    closed = models.DateTimeField(null=True, blank=True)
    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.SET_NULL, null=True, related_name="+"
    )
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.SET_NULL, null=True, related_name="+"
    )

    objects = SittingQuerySet.as_manager()

    class Meta:
        verbose_name = "visit"
        ordering = ["-opened"]
        constraints = [
            models.UniqueConstraint(
                fields=["table"],
                condition=models.Q(closed__isnull=True),
                name="one_visit_at_a_time",
            )
        ]

    def __str__(self):
        return f"{self.table}, {timezone.localtime(self.opened):%d %b %H:%M}"


class OrderQuerySet(models.QuerySet):
    def with_total(self):
        return self.annotate(total=sum_of_lines(order=models.OuterRef("pk")))

    def at_work(self):
        """What the kitchen still has to do."""
        return self.filter(status__in=[Order.Status.NEW, Order.Status.COOKING])


class Order(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        COOKING = "cooking", "Cooking"
        READY = "ready", "Ready"
        DONE = "done", "Done"
        CANCELLED = "cancelled", "Cancelled"

    branch = models.ForeignKey(
        Branch, models.PROTECT, related_name="orders", verbose_name="restaurant"
    )
    # Without one, it's for pickup.
    sitting = models.ForeignKey(
        Sitting, models.PROTECT, null=True, blank=True, related_name="orders", verbose_name="visit"
    )
    day = models.DateField()
    number = models.PositiveIntegerField(help_text="Starts again at 1 every day.")
    code = models.CharField(max_length=20, unique=True, default=make_code, editable=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW)
    name = models.CharField(max_length=60, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    pickup_at = models.DateTimeField(null=True, blank=True)
    # Of somebody's session, so that they find their orders again.
    owner = models.CharField(max_length=40, blank=True, editable=False, db_index=True)
    created = models.DateTimeField(default=timezone.now)
    start_by = models.DateTimeField(help_text="When the kitchen should start.")
    ready = models.DateTimeField(null=True, blank=True)
    done = models.DateTimeField(null=True, blank=True)

    objects = OrderQuerySet.as_manager()

    class Meta:
        ordering = ["-created"]
        permissions = [
            ("cook_order", "Can move orders on in the kitchen"),
            ("cancel_order", "Can cancel orders"),
            ("view_takings", "Can see how much was ordered"),
        ]
        indexes = [models.Index(fields=["branch", "status"])]
        constraints = [
            models.UniqueConstraint(
                fields=["branch", "day", "number"], name="order_number_once_a_day"
            )
        ]

    def __str__(self):
        return f"Order {self.number}, {self.branch}"

    def get_absolute_url(self):
        return reverse("order", args=[self.code])

    @property
    def place(self):
        return self.sitting.table.label if self.sitting_id else "Pickup"

    @property
    def is_open(self):
        return self.status not in (self.Status.DONE, self.Status.CANCELLED)

    @property
    def guest_status(self):
        """How it is, in the words for a guest."""
        return {
            "new": "In line at the kitchen",
            "cooking": "Being cooked",
            "ready": "Ready, on its way to you" if self.sitting_id else "Ready to pick up",
            "done": "Served" if self.sitting_id else "Collected",
            "cancelled": "Cancelled",
        }[self.status]


class OrderLine(models.Model):
    order = models.ForeignKey(Order, models.CASCADE, related_name="lines")
    dish = models.ForeignKey(Dish, models.SET_NULL, null=True, related_name="+")
    # As they were at that moment. The menu changes, a bill doesn't.
    name = models.CharField(max_length=80)
    price = models.DecimalField(**PRICE)
    quantity = models.PositiveSmallIntegerField()
    remark = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["pk"]
        verbose_name = "line"

    def __str__(self):
        return f"{self.quantity} × {self.name}"

    @property
    def total(self):
        return self.price * self.quantity


class Call(models.Model):
    class Kind(models.TextChoices):
        WAITER = "waiter", "A waiter, please"
        BILL = "bill", "The bill, please"

    sitting = models.ForeignKey(Sitting, models.CASCADE, related_name="calls")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    created = models.DateTimeField(default=timezone.now)
    answered = models.DateTimeField(null=True, blank=True)
    answered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        ordering = ["created"]
        constraints = [
            # Somebody who presses ten times calls once.
            models.UniqueConstraint(
                fields=["sitting", "kind"],
                condition=models.Q(answered__isnull=True),
                name="one_call_at_a_time",
            )
        ]

    def __str__(self):
        return f"{self.get_kind_display()} ({self.sitting.table})"


class BasketLine(models.Model):
    """
    What somebody has chosen and not sent. In the database and not in the session, because two quick
    taps would overwrite each other there.
    """

    owner = models.CharField(max_length=40)
    # The table's code, or "pickup". One phone can have a basket for each.
    place = models.CharField(max_length=20)
    item = models.ForeignKey(MenuItem, models.CASCADE, related_name="+")
    quantity = models.PositiveSmallIntegerField(default=0)
    remark = models.CharField(max_length=120, blank=True)
    created = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "place", "item"], name="basket_line_once")
        ]

    def __str__(self):
        return f"{self.quantity} × {self.item}"
