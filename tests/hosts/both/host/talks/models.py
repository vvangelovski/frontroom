from django.conf import settings
from django.db import models
from django.utils.translation import get_language
from wagtail.models import Site


class TalkQuerySet(models.QuerySet):
    def public(self, request):
        site = Site.find_for_request(request) if request else None
        if not site:
            return self.none()
        return self.filter(is_public=True, site=site, language=get_language())


class Talk(models.Model):
    title = models.CharField(max_length=100)
    seats = models.PositiveIntegerField()
    is_public = models.BooleanField(default=False)
    site = models.ForeignKey(Site, models.PROTECT, null=True, related_name="+")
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
