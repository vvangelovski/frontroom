import uuid

from django.conf import settings
from django.db import models


class Topic(models.Model):
    name = models.CharField(max_length=50)
    slug = models.SlugField(unique=True)

    def __str__(self):
        return self.name


class Course(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    # Which of the two schools gives it. Each block on the page shows one.
    school = models.CharField(max_length=20)
    topics = models.ManyToManyField(Topic, blank=True)
    members_only = models.BooleanField(default=False)
    places = models.PositiveIntegerField(default=10)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Enrolment(models.Model):
    course = models.ForeignKey(Course, models.PROTECT, related_name="enrolments")
    name = models.CharField(max_length=100)
    email = models.EmailField()
    code = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    # Whose it is, if they were signed in. Not found by the email: anyone can type one.
    account = models.ForeignKey(settings.AUTH_USER_MODEL, models.SET_NULL, null=True, blank=True)

    def __str__(self):
        return self.name
