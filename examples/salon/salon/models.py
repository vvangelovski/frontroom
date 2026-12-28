from datetime import UTC, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import IntegrityError, models, transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import get_random_string

QUARTER = timedelta(minutes=15)


class Taken(Exception):
    """Somebody else has this time."""


def make_code():
    return get_random_string(24)


def is_on_the_quarter(moment):
    return not (moment.minute % 15 or moment.second or moment.microsecond)


def check_quarters(minutes):
    if minutes % 15:
        raise ValidationError("Use quarters of an hour: 15, 30, 45 and so on.")


MINUTES = [MinValueValidator(15), MaxValueValidator(8 * 60), check_quarters]


class PublicQuerySet(models.QuerySet):
    def public(self):
        """The one place that says what strangers may see."""
        return self.filter(is_listed=True)


class ServiceQuerySet(PublicQuerySet):
    def public(self):
        """Also needs somebody who can do it, or the page would have no times on it, ever."""
        able = Stylist.objects.public().filter(services=models.OuterRef("pk"))
        return super().public().filter(models.Exists(able))


class Service(models.Model):
    class Group(models.TextChoices):
        CUT = "1cut", "Cuts"
        COLOUR = "2colour", "Colour"
        CARE = "3care", "Care"

    name = models.CharField(max_length=60)
    slug = models.SlugField(max_length=70, unique=True)
    group = models.CharField(max_length=10, choices=Group.choices, default=Group.CUT)
    about = models.CharField(max_length=250, blank=True)
    minutes = models.PositiveSmallIntegerField(
        default=45, validators=MINUTES, help_text="With washing the brushes afterwards."
    )
    price = models.DecimalField(
        "price in €", max_digits=6, decimal_places=2, validators=[MinValueValidator(0)]
    )
    is_from = models.BooleanField(
        "from", default=False, help_text="It can cost more, such as for long hair."
    )
    is_listed = models.BooleanField("on the website", default=True)

    objects = ServiceQuerySet.as_manager()

    class Meta:
        ordering = ["group", "price", "name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("book", args=[self.slug])


class Stylist(models.Model):
    name = models.CharField(max_length=60)
    slug = models.SlugField(max_length=70, unique=True)
    about = models.CharField(max_length=250, blank=True)
    services = models.ManyToManyField(Service, related_name="stylists", blank=True)
    is_listed = models.BooleanField(
        "on the website", default=True, help_text="Can be booked online."
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        models.SET_NULL,
        blank=True,
        null=True,
        related_name="stylist",
        verbose_name="account",
        help_text="Lets them see their own bookings here.",
    )
    phone = models.CharField(
        max_length=30, blank=True, help_text="For the salon. Never on the website."
    )

    objects = PublicQuerySet.as_manager()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Hours(models.Model):
    class Day(models.IntegerChoices):
        MONDAY = 0, "Monday"
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    stylist = models.ForeignKey(Stylist, models.CASCADE, related_name="hours")
    weekday = models.PositiveSmallIntegerField("day", choices=Day.choices)
    starts = models.TimeField("from")
    ends = models.TimeField("until")

    class Meta:
        ordering = ["weekday", "starts"]
        verbose_name = verbose_name_plural = "working hours"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends__gt=models.F("starts")),
                name="hours_end_after_they_start",
                violation_error_message="“Until” has to be after “from”.",
            )
        ]

    def __str__(self):
        return f"{self.get_weekday_display()} {self.starts:%H:%M} to {self.ends:%H:%M}"


class TimeOff(models.Model):
    stylist = models.ForeignKey(
        Stylist,
        models.CASCADE,
        related_name="time_off",
        blank=True,
        null=True,
        help_text="Leave this empty to close the whole salon.",
    )
    starts = models.DateTimeField("from")
    ends = models.DateTimeField("until")
    reason = models.CharField(
        max_length=100, blank=True, help_text="For the salon. Never on the website."
    )

    class Meta:
        ordering = ["-starts"]
        verbose_name = verbose_name_plural = "time off"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends__gt=models.F("starts")),
                name="time_off_ends_after_it_starts",
                violation_error_message="“Until” has to be after “from”.",
            )
        ]

    def __str__(self):
        start = timezone.localtime(self.starts)
        return f"{self.stylist or 'Salon closed'}, {start:%d %b %Y}"

    def bookings(self):
        """Those that nobody can keep now. Somebody has to call these people."""
        found = Booking.objects.holding().filter(starts__lt=self.ends, ends__gt=self.starts)
        return found.filter(stylist=self.stylist) if self.stylist_id else found


class BookingQuerySet(models.QuerySet):
    def holding(self):
        """Those that keep their time. Others can have the time of the rest."""
        return self.filter(status__in=Booking.HOLDING)


class Booking(models.Model):
    class Status(models.TextChoices):
        BOOKED = "booked", "Booked"
        ARRIVED = "arrived", "Arrived"
        DONE = "done", "Done"
        MISSED = "missed", "Didn’t come"
        CANCELLED = "cancelled", "Cancelled"

    HOLDING = [Status.BOOKED, Status.ARRIVED, Status.DONE]

    service = models.ForeignKey(Service, models.PROTECT, related_name="bookings")
    stylist = models.ForeignKey(Stylist, models.PROTECT, related_name="bookings")
    starts = models.DateTimeField("start")
    minutes = models.PositiveSmallIntegerField(
        blank=True, validators=MINUTES, help_text="Leave empty for what the service takes."
    )
    ends = models.DateTimeField("end", editable=False)
    price = models.DecimalField(
        "price in €",
        max_digits=6,
        decimal_places=2,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="Leave empty for the price of the service.",
    )
    name = models.CharField(max_length=100)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    wish = models.TextField("their note", max_length=500, blank=True)
    note = models.TextField(
        "our own note", blank=True, help_text="Never on the website or in an email."
    )
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.BOOKED, editable=False
    )
    is_online = models.BooleanField("booked online", default=False, editable=False)
    # The address of the public page. A number could be guessed.
    code = models.CharField(max_length=24, unique=True, default=make_code, editable=False)
    # The start they were reminded of. After a move it's another one, so they're reminded again.
    reminded_of = models.DateTimeField(blank=True, null=True, editable=False)
    created = models.DateTimeField(auto_now_add=True)

    objects = BookingQuerySet.as_manager()

    class Meta:
        ordering = ["-starts"]
        indexes = [models.Index(fields=["starts"], name="booking_starts")]
        permissions = [
            ("run_booking", "Can mark as arrived, done or missed"),
            ("cancel_booking", "Can cancel and put back"),
            ("see_every_booking", "Can see the bookings of all stylists"),
        ]

    def __str__(self):
        return f"{self.name}, {timezone.localtime(self.starts):%a %d %b %H:%M}"

    def save(self, *args, **kwargs):
        """
        Takes the quarters of the stylist, whoever saves. Raises ``Taken``, and changes nothing,
        if one of them is somebody else's. The database decides that, not a check beforehand.
        """
        self.fill_in()
        if not is_on_the_quarter(self.starts):
            raise ValueError("A booking starts on the quarter hour.")
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = {*kwargs["update_fields"], "minutes", "price", "ends"}
        try:
            with transaction.atomic():
                self.lock()
                super().save(*args, **kwargs)
                self.take_quarters()
        except IntegrityError as error:
            if self._is_taken(error):
                raise Taken from error
            raise

    save.alters_data = True

    def get_absolute_url(self):
        return reverse("booking", args=[self.code])

    def clean(self):
        errors = {}
        if self.starts and not is_on_the_quarter(self.starts):
            errors["starts"] = "Start on the quarter hour, such as 10:00 or 10:15."
        both = self.service_id and self.stylist_id
        if both and not self.stylist.services.filter(pk=self.service_id).exists():
            errors["stylist"] = f"{self.stylist} doesn’t do “{self.service}”."
        needs_time = self.starts and self.stylist_id and self.status in self.HOLDING
        if needs_time and not errors and (other := self.in_the_way().first()):
            errors["starts"] = f"{self.stylist} has somebody then: {other}."
        if errors:
            raise ValidationError(errors)

    def fill_in(self):
        """What follows from the service, unless somebody chose it."""
        # Adding an hour to a local time is wrong on the night the clocks change.
        self.starts = self.starts.astimezone(UTC)
        if self.minutes is None:
            self.minutes = self.service.minutes
        if self.price is None:
            self.price = self.service.price
        self.ends = self.starts + timedelta(minutes=self.minutes)

    def in_the_way(self):
        """Other bookings of the stylist for some of the same time. For a friendly message."""
        minutes = self.minutes or (self.service.minutes if self.service_id else 15)
        return (
            Booking.objects.holding()
            .filter(
                stylist=self.stylist_id,
                starts__lt=self.starts + timedelta(minutes=minutes),
                ends__gt=self.starts,
            )
            .exclude(pk=self.pk)
            .order_by("starts")
        )

    def lock(self):
        """
        Waits until nobody else changes this booking or the day of its stylist. Without it, two
        people who swap their times could wait for each other for ever. Always the booking first.
        """
        stylists = {self.stylist_id}
        if self.pk:
            before = Booking.objects.select_for_update().filter(pk=self.pk).first()
            if before:
                stylists.add(before.stylist_id)
        found = Stylist.objects.select_for_update().filter(pk__in=stylists)
        list(found.order_by("pk"))

    def take_quarters(self):
        self.quarters.all().delete()
        if self.status not in self.HOLDING:
            return
        # Always in the same order, so that two of these never wait for each other.
        Quarter.objects.bulk_create(
            Quarter(stylist_id=self.stylist_id, starts=self.starts + QUARTER * n, booking=self)
            for n in range(self.minutes // 15)
        )

    @staticmethod
    def _is_taken(error):
        # PostgreSQL gives the name of the constraint, SQLite the columns.
        text = str(error)
        return "one_customer_at_a_time" in text or "salon_quarter.stylist_id" in text


class Quarter(models.Model):
    """
    A quarter of an hour of one stylist. There's one row for each that's taken, and the database
    allows no second one. That holds on every database, and for everything that saves.
    """

    stylist = models.ForeignKey(Stylist, models.PROTECT, related_name="+")
    starts = models.DateTimeField()
    booking = models.ForeignKey(Booking, models.CASCADE, related_name="quarters")

    class Meta:
        ordering = ["starts"]
        constraints = [
            models.UniqueConstraint(fields=["stylist", "starts"], name="one_customer_at_a_time")
        ]

    def __str__(self):
        return f"{self.stylist}, {self.starts:%d %b %H:%M}"
