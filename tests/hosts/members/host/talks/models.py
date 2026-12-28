from django.conf import settings
from django.db import models


class Talk(models.Model):
    title = models.CharField(max_length=100)
    seats = models.PositiveIntegerField()
    is_public = models.BooleanField(default=False)
    speaker = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, null=True, blank=True, related_name="talks"
    )

    class Meta:
        ordering = ["title"]
        permissions = [("see_every_talk", "Can see the talks of every speaker")]

    def __str__(self):
        return self.title


class Booking(models.Model):
    talk = models.ForeignKey(Talk, models.PROTECT, related_name="bookings")
    name = models.CharField(max_length=100)
    email = models.EmailField()

    def __str__(self):
        return f"{self.name}: {self.talk}"
