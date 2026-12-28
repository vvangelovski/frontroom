from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models.functions import Coalesce
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import get_random_string

FRESH = timedelta(days=30)  # Nothing is sold online that's best before a day sooner than this.


def make_code():
    return get_random_string(24)


def next_number():
    return (Batch.objects.aggregate(last=models.Max("number"))["last"] or 0) + 1


def price(label, **more):
    return models.DecimalField(
        label, max_digits=7, decimal_places=2, validators=[MinValueValidator(0)], **more
    )


class Allergen(models.TextChoices):
    """Annex II of Regulation (EU) No 1169/2011. The words are the ones to put on the label."""

    GLUTEN = "gluten"
    CRUSTACEANS = "crustaceans"
    EGGS = "eggs"
    FISH = "fish"
    PEANUTS = "peanuts"
    SOYA = "soya"
    MILK = "milk"
    NUTS = "nuts"
    CELERY = "celery"
    MUSTARD = "mustard"
    SESAME = "sesame"
    SULPHITES = "sulphites"
    LUPIN = "lupin"
    MOLLUSCS = "molluscs"


class Ingredient(models.Model):
    name = models.CharField(
        max_length=80, unique=True, help_text="As on the label, such as “cider vinegar”."
    )
    allergen = models.CharField(
        max_length=20,
        choices=Allergen.choices,
        blank=True,
        help_text="If it is one, or has one in it. It’s set in bold on every label.",
    )

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ProductQuerySet(models.QuerySet):
    def public(self):
        """The one place that says what strangers may see."""
        return self.filter(is_listed=True)


class Product(models.Model):
    class Heat(models.IntegerChoices):
        MILD = 1, "1, for children who dare"
        WARM = 2, "2, warm"
        HOT = 3, "3, hot"
        VERY_HOT = 4, "4, very hot"
        SORRY = 5, "5, you were warned"

    NUTRITION = {
        "energy_kj": "Energy (kJ)",
        "energy_kcal": "Energy (kcal)",
        "fat": "Fat",
        "saturates": "of which saturates",
        "carbohydrate": "Carbohydrate",
        "sugars": "of which sugars",
        "protein": "Protein",
        "salt": "Salt",
    }

    name = models.CharField(max_length=60)
    slug = models.SlugField(max_length=70, unique=True)
    kind = models.CharField(
        "what it is", max_length=120, help_text="The name of the food by law, such as “carrot and chilli sauce”."
    )  # fmt: skip
    about = models.TextField(blank=True)
    heat = models.PositiveSmallIntegerField(choices=Heat.choices, default=Heat.WARM)
    colour = models.CharField(
        max_length=7,
        default="#d4502a",
        validators=[RegexValidator(r"^#[0-9a-fA-F]{6}$", "Such as #d4502a.")],
        help_text="Of the sauce in the drawn bottle, such as #d4502a.",
    )
    ml = models.PositiveSmallIntegerField("content in ml", default=100)
    grams = models.PositiveIntegerField(
        "weight in grams", default=260, help_text="With the glass, for the price of shipping."
    )
    price = price("price in €")
    most = models.PositiveSmallIntegerField(
        "most per order", default=6, validators=[MinValueValidator(1), MaxValueValidator(99)]
    )
    takes_text = models.BooleanField(
        "name on the label", default=False, help_text="People can have a name put on it."
    )
    is_listed = models.BooleanField("on the website", default=True)
    may_contain = models.CharField(
        max_length=200, blank=True, help_text="Traces, from the kitchen."
    )
    storage = models.CharField(
        max_length=200, default="Keep in the fridge once open, and use within 3 months."
    )
    energy_kj = models.PositiveSmallIntegerField("energy in kJ", null=True, blank=True)
    energy_kcal = models.PositiveSmallIntegerField("energy in kcal", null=True, blank=True)
    fat = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    saturates = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    carbohydrate = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    sugars = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    protein = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    salt = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ["heat", "name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("product", args=[self.slug])

    @property
    def drops(self):
        """Where they are on the drawn bottle, one for each step of heat."""
        return [30 + 8 * (n - (self.heat - 1) / 2) for n in range(self.heat)]

    def clean(self):
        given = [getattr(self, name) is not None for name in self.NUTRITION]
        if any(given) and not all(given):
            raise ValidationError("Fill in all of the nutrition for 100 ml, or none of it.")

    def label(self):
        """
        What has to be on the label, as plain data. The heaviest ingredient comes first. The weights
        themselves are nobody's business, except for the percentages that the law asks for.
        """
        lines = list(self.recipe.select_related("ingredient").order_by("-grams", "pk"))
        whole = sum(line.grams for line in lines)
        nutrition = None
        if self.energy_kj is not None:
            nutrition = [(name, str(getattr(self, key))) for key, name in self.NUTRITION.items()]
        return {
            "name": self.name,
            "kind": self.kind,
            "ml": self.ml,
            "ingredients": [
                {
                    "name": line.ingredient.name,
                    "percent": line.percent_of(whole) if line.is_shown else "",
                    "allergen": line.ingredient.allergen,
                    # Bold where it is: "mustard seeds", but "Worcester sauce (fish)".
                    "is_named": line.ingredient.allergen in line.ingredient.name.lower(),
                }
                for line in lines
            ],
            "may_contain": self.may_contain,
            "storage": self.storage,
            "nutrition": nutrition,
        }


class RecipeLine(models.Model):
    product = models.ForeignKey(Product, models.CASCADE, related_name="recipe")
    ingredient = models.ForeignKey(Ingredient, models.PROTECT)
    grams = models.PositiveIntegerField(
        validators=[MinValueValidator(1)], help_text="In one pot, before it cooks. Never on the website."
    )  # fmt: skip
    is_shown = models.BooleanField(
        "show the percentage",
        default=False,
        help_text="Needed for what’s in the name or drawn on the label.",
    )

    class Meta:
        ordering = ["-grams", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["product", "ingredient"], name="each_ingredient_once")
        ]

    def __str__(self):
        return str(self.ingredient)

    def percent_of(self, whole):
        share = Decimal(self.grams) * 100 / whole
        return f"{share.quantize(Decimal(1) if share >= 1 else Decimal('0.1'), ROUND_HALF_UP)}%"


class BatchQuerySet(models.QuerySet):
    def with_taken(self):
        """Adds ``taken``: bottles that are sold, ordered in advance, or held for a payment."""
        held = (
            OrderLine.objects.filter(Order.holding("order__"), batch=models.OuterRef("pk"))
            .order_by()
            .values("batch")
            .annotate(sum=models.Sum("quantity"))
            .values("sum")
        )
        return self.annotate(taken=Coalesce(models.Subquery(held), 0))

    def on_offer(self):
        """What people can order now, the bottles that keep the shortest first."""
        planned, on_sale = Batch.Status.PLANNED, Batch.Status.ON_SALE
        return (
            self.filter(
                models.Q(status=on_sale, best_before__gte=timezone.localdate() + FRESH)
                | models.Q(status=planned, is_announced=True)
            )
            .with_taken()
            .order_by(
                models.Case(models.When(status=on_sale, then=0), default=1),
                "best_before",
                "due",
                "number",
            )
        )


class Batch(models.Model):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        ON_SALE = "on_sale", "On sale"
        PULLED = "pulled", "Pulled"

    number = models.PositiveIntegerField(
        unique=True, default=next_number, help_text="On the label."
    )
    product = models.ForeignKey(Product, models.PROTECT, related_name="batches")
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PLANNED, editable=False
    )
    due = models.DateField("bottled on", help_text="Or the day you plan to.")
    is_announced = models.BooleanField(
        "say so on the website", default=True, help_text="While it’s planned: “Back in February”."
    )
    in_advance = models.PositiveIntegerField(
        "can be ordered in advance",
        default=0,
        help_text="How many bottles people can pay for before they exist. Stay below what you expect to fill.",
    )
    made = models.PositiveIntegerField("bottles filled", null=True, blank=True)
    kept_back = models.PositiveIntegerField(
        default=0, help_text="For markets and tastings, or broken. They aren’t sold on the website."
    )
    best_before = models.DateField(null=True, blank=True)
    note = models.TextField("our own note", blank=True, help_text="Never on the website.")
    # What was printed. The recipe may change afterwards, the bottles don't.
    printed = models.JSONField(null=True, editable=False)

    objects = BatchQuerySet.as_manager()

    class Meta:
        ordering = ["-due", "-number"]
        verbose_name_plural = "batches"
        permissions = [("sell_batch", "Can put on sale and pull")]

    def __str__(self):
        return f"{self.product}, batch {self.number}"

    @property
    def for_sale(self):
        """How many can be sold in all."""
        if self.status == self.Status.PLANNED:
            return self.in_advance
        if self.status == self.Status.ON_SALE:
            return (self.made or 0) - self.kept_back
        return 0

    @property
    def left(self):
        """Needs ``with_taken()``."""
        return max(self.for_sale - self.taken, 0)

    def label(self):
        return self.printed or self.product.label()


class Zone(models.Model):
    name = models.CharField(max_length=60, unique=True)
    takes = models.CharField(max_length=60, help_text="Such as “2 to 4 working days”.")
    free_from = price("free from €", null=True, blank=True)

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return self.name


class Country(models.Model):
    code = models.CharField(
        max_length=2, primary_key=True, validators=[RegexValidator("^[A-Z]{2}$")]
    )
    name = models.CharField(max_length=60)
    zone = models.ForeignKey(Zone, models.CASCADE, related_name="countries")

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "countries"

    def __str__(self):
        return self.name


class Rate(models.Model):
    zone = models.ForeignKey(Zone, models.CASCADE, related_name="rates")
    up_to = models.PositiveIntegerField("up to grams", help_text="With the box.")
    price = price("price in €")

    class Meta:
        ordering = ["up_to"]
        constraints = [models.UniqueConstraint(fields=["zone", "up_to"], name="one_price_a_weight")]

    def __str__(self):
        return f"up to {self.up_to} g"


class OrderQuerySet(models.QuerySet):
    def _with_batch(self, **which):
        return models.Exists(OrderLine.objects.filter(order=models.OuterRef("pk"), **which))

    def to_pack(self):
        others = OrderLine.objects.filter(order=models.OuterRef("pk")).exclude(
            batch__status=Batch.Status.ON_SALE
        )
        return self.filter(~models.Exists(others), status=Order.Status.PAID)

    def held_up(self):
        """Paid, but with something from a batch that was pulled. Somebody has to cancel them."""
        return self.filter(
            self._with_batch(batch__status=Batch.Status.PULLED), status=Order.Status.PAID
        )

    def waiting(self):
        """Paid, and part of it isn't bottled yet."""
        return self.filter(
            self._with_batch(batch__status=Batch.Status.PLANNED), status=Order.Status.PAID
        )


class Order(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "Waiting for payment"
        PAID = "paid", "Paid"
        SENT = "sent", "Sent"
        CANCELLED = "cancelled", "Cancelled"
        REFUNDED = "refunded", "Refunded after sending"
        EXPIRED = "expired", "Never paid"

    # The address of the customer's page. A number could be guessed.
    code = models.CharField(max_length=24, unique=True, default=make_code, editable=False)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.NEW, editable=False
    )
    name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=30, blank=True)
    is_pickup = models.BooleanField("picks it up", default=False, editable=False)
    street = models.CharField("street and number", max_length=150, blank=True)
    more = models.CharField("flat, floor or company", max_length=100, blank=True)
    postcode = models.CharField(max_length=20, blank=True)
    city = models.CharField("town", max_length=80, blank=True)
    country = models.ForeignKey(Country, models.PROTECT, null=True, blank=True, editable=False)
    wish = models.CharField("message to us", max_length=300, blank=True)
    note = models.TextField("our own note", blank=True, help_text="The customer doesn’t see it.")
    shipping = price("shipping in €", default=0, editable=False)
    total = price("total in €", default=0, editable=False)
    tracking = models.CharField("tracking number", max_length=80, blank=True)
    created = models.DateTimeField(default=timezone.now, editable=False)
    held_until = models.DateTimeField(editable=False)
    paid = models.DateTimeField(null=True, editable=False)
    sent = models.DateTimeField(null=True, editable=False)
    # The attempt to pay, its page, and the payment once there is one. See payments.py.
    session = models.CharField(max_length=255, blank=True, editable=False)
    session_url = models.TextField(blank=True, editable=False)
    payment = models.CharField(max_length=255, blank=True, editable=False)
    owes_news = models.BooleanField(default=False, editable=False)

    objects = OrderQuerySet.as_manager()

    class Meta:
        ordering = ["-created"]
        permissions = [
            ("send_order", "Can mark as sent"),
            ("refund_order", "Can cancel and refund"),
        ]

    def __str__(self):
        return f"{self.number}, {self.name}"

    def get_absolute_url(self):
        return reverse("order", args=[self.code])

    @property
    def number(self):
        return f"MP-{1000 + self.pk}"

    @classmethod
    def holding(cls, path=""):
        """Those whose bottles nobody else can have. ``path`` leads to the order."""
        kept = [cls.Status.PAID, cls.Status.SENT, cls.Status.REFUNDED]
        return models.Q(**{f"{path}status__in": kept}) | models.Q(
            **{f"{path}status": cls.Status.NEW, f"{path}held_until__gt": timezone.now()}
        )

    @property
    def is_held(self):
        return self.status == self.Status.NEW and self.held_until > timezone.now()

    @property
    def planned(self):
        """The last batch it waits for."""
        batches = [
            line.batch for line in self.lines.all() if line.batch.status == Batch.Status.PLANNED
        ]
        return max(batches, key=lambda batch: batch.due, default=None)

    @property
    def is_pulled(self):
        return any(line.batch.status == Batch.Status.PULLED for line in self.lines.all())

    @property
    def goods(self):
        return self.total - self.shipping


class OrderLine(models.Model):
    order = models.ForeignKey(Order, models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, models.PROTECT, related_name="lines")
    batch = models.ForeignKey(Batch, models.PROTECT, related_name="lines")
    quantity = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    price = price("price in €")
    text = models.CharField("name on the label", max_length=24, blank=True)

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return f"{self.quantity} × {self.product}"

    @property
    def sum(self):
        return self.quantity * self.price


class Refund(models.Model):
    order = models.ForeignKey(Order, models.PROTECT, related_name="refunds")
    payment = models.CharField(max_length=255)
    amount = price("amount in €")
    reason = models.CharField(max_length=60)
    created = models.DateTimeField(auto_now_add=True)
    done = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return f"€{self.amount} for {self.order.number}"


class Notice(models.Model):
    """Deleted as soon as the email is sent."""

    product = models.ForeignKey(Product, models.CASCADE, related_name="notices")
    email = models.EmailField()
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created"]
        constraints = [models.UniqueConstraint(fields=["product", "email"], name="one_notice_each")]

    def __str__(self):
        return f"{self.email} for {self.product}"
