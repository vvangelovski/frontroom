"""Who may change what: a room has one owner, a workshop belongs to a school with several members."""

from django.conf import settings
from django.db import models


class School(models.Model):
    name = models.CharField(max_length=100)
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="schools")

    class Meta:
        permissions = [("see_everything", "Can see the records of every school")]

    def __str__(self):
        return self.name


class Room(models.Model):
    name = models.CharField(max_length=100)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="rooms")

    def __str__(self):
        return self.name


class Workshop(models.Model):
    name = models.CharField(max_length=100)
    school = models.ForeignKey(School, models.CASCADE)
    rooms = models.ManyToManyField(Room, blank=True)

    def __str__(self):
        return self.name


class Session(models.Model):
    workshop = models.ForeignKey(Workshop, models.CASCADE, related_name="sessions")
    room = models.ForeignKey(Room, models.PROTECT)
    day = models.DateField()

    def __str__(self):
        return f"{self.workshop}, {self.day}"
