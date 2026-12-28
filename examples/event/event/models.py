import uuid
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Count, F, Q
from django.urls import reverse
from django.utils import timezone


class Room(models.Model):
    name = models.CharField(max_length=50, unique=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "name"]

    def __str__(self):
        return self.name


class Speaker(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    about = models.CharField(max_length=200, blank=True)
    website = models.URLField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Session(models.Model):
    class Kind(models.TextChoices):
        TALK = "talk", "Talk"
        WORKSHOP = "workshop", "Workshop"
        BREAK = "break", "Break"

    title = models.CharField(max_length=120)
    slug = models.SlugField(max_length=120, unique=True)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.TALK)
    room = models.ForeignKey(
        Room,
        models.PROTECT,
        blank=True,
        null=True,
        related_name="sessions",
        help_text="Empty for a break that’s for everyone.",
    )
    start = models.DateTimeField()
    minutes = models.PositiveSmallIntegerField(
        default=40, validators=[MinValueValidator(5), MaxValueValidator(480)]
    )
    speakers = models.ManyToManyField(Speaker, blank=True, related_name="sessions")
    summary = models.TextField(blank=True)
    is_cancelled = models.BooleanField("cancelled", default=False)
    notice = models.CharField(
        max_length=120,
        blank=True,
        help_text="Shown on the timetable, such as “Starts 10 minutes late”.",
    )

    class Meta:
        ordering = ["start", "room__position"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("session", args=[self.slug])

    @property
    def end(self):
        return self.start + timedelta(minutes=self.minutes)

    @property
    def is_on(self):
        return not self.is_cancelled and self.start <= timezone.now() < self.end

    def clean(self):
        if self.kind != self.Kind.BREAK and not self.room_id:
            raise ValidationError({"room": "Only a break can do without a room."})
        if not self.start or not self.minutes or not self.room_id or self.is_cancelled:
            return
        near = Session.objects.filter(
            room=self.room_id,
            is_cancelled=False,
            start__lt=self.end,
            start__gt=self.start - timedelta(hours=8),  # The longest there is.
        ).exclude(pk=self.pk)
        for other in near:
            if other.end > self.start:
                raise ValidationError({"room": f"“{other}” is there at that time."})


class TicketKindQuerySet(models.QuerySet):
    def with_left(self):
        used = Count("tickets", filter=~Q(tickets__status=Ticket.Status.CANCELLED))
        return self.annotate(left=F("places") - used)


class TicketKind(models.Model):
    name = models.CharField(max_length=60, unique=True)
    about = models.CharField(max_length=160, blank=True)
    price = models.DecimalField(max_digits=6, decimal_places=2, validators=[MinValueValidator(0)])
    places = models.PositiveIntegerField()
    is_on_sale = models.BooleanField("on sale", default=True)

    objects = TicketKindQuerySet.as_manager()

    class Meta:
        ordering = ["price"]

    def __str__(self):
        return self.name


class Ticket(models.Model):
    class Status(models.TextChoices):
        RESERVED = "reserved", "Reserved"
        PAID = "paid", "Paid"
        CANCELLED = "cancelled", "Cancelled"

    kind = models.ForeignKey(TicketKind, models.PROTECT, related_name="tickets")
    name = models.CharField(max_length=100)
    email = models.EmailField()
    # Who knows this can see the ticket and give it back, so it can't be guessed.
    code = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.RESERVED, editable=False
    )
    reserved = models.DateTimeField(auto_now_add=True)
    arrived = models.DateTimeField(blank=True, null=True, editable=False)

    class Meta:
        ordering = ["-reserved"]
        permissions = [("admit_ticket", "Can let people in")]

    def __str__(self):
        return f"{self.name}, {self.kind}"

    def get_absolute_url(self):
        return reverse("ticket", args=[self.code])

    @property
    def short_code(self):
        return self.code.hex[:6].upper()
