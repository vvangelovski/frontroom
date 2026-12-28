from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse


class Kind(models.Model):
    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "kind of repair"
        verbose_name_plural = "kinds of repair"

    def __str__(self):
        return self.name


class Place(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Waiting for review"
        PUBLISHED = "published", "Published"
        HIDDEN = "hidden", "Hidden"

    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True)
    kinds = models.ManyToManyField(Kind, related_name="places")
    summary = models.CharField(max_length=160, help_text="What people see in the list.")
    description = models.TextField(blank=True)
    street = models.CharField(max_length=120)
    area = models.CharField(max_length=60, blank=True)
    latitude = models.FloatField(
        blank=True,
        null=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
        help_text="Without both numbers it isn’t on the map.",
    )
    longitude = models.FloatField(
        blank=True, null=True, validators=[MinValueValidator(-180), MaxValueValidator(180)]
    )
    hours = models.TextField("opening hours", blank=True, help_text="One line for each.")
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    website = models.URLField(blank=True)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.SUBMITTED, editable=False
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        models.SET_NULL,
        blank=True,
        null=True,
        related_name="places",
        help_text="May change this entry.",
    )
    sent_by = models.EmailField(
        "sent in by", blank=True, editable=False, help_text="Never shown on the website."
    )
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        permissions = [("publish_place", "Can publish places")]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("place", args=[self.slug])

    def as_marker(self):
        return {
            "lat": self.latitude,
            "lng": self.longitude,
            "title": self.name,
            "note": self.street,
            "url": self.get_absolute_url(),
        }
