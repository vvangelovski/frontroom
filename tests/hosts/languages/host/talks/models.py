from django.conf import settings
from django.db import models
from django.utils.translation import get_language


class TalkQuerySet(models.QuerySet):
    def public(self):
        """In the language of this page."""
        return self.filter(is_public=True, language=get_language())


class Talk(models.Model):
    title = models.CharField(max_length=100)
    seats = models.PositiveIntegerField()
    is_public = models.BooleanField(default=False)
    language = models.CharField(max_length=10, choices=settings.LANGUAGES, default="en")

    objects = TalkQuerySet.as_manager()

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title


class Booking(models.Model):
    talk = models.ForeignKey(Talk, models.PROTECT, related_name="bookings")
    name = models.CharField(max_length=100)
    email = models.EmailField()

    def __str__(self):
        return f"{self.name}: {self.talk}"
