import secrets

from django.db import models


def make_code():
    return secrets.token_hex(4)


class Talk(models.Model):
    title = models.CharField(max_length=100)
    seats = models.PositiveIntegerField()
    is_public = models.BooleanField(default=False)
    is_over = models.BooleanField(default=False)

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title


class Booking(models.Model):
    talk = models.ForeignKey(Talk, models.PROTECT, related_name="bookings")
    name = models.CharField(max_length=100)
    email = models.EmailField()
    code = models.CharField(max_length=20, default=make_code)
    is_there = models.BooleanField(default=False)

    class Meta:
        permissions = [("welcome_guest", "Can welcome guests at the door")]

    def __str__(self):
        return f"{self.name}: {self.talk}"
