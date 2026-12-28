from django.db import models
from wagtail.models import Site


class TalkQuerySet(models.QuerySet):
    def public(self, request):
        """Of the site that was asked for. Nothing else keeps the two apart, so without a request there are none."""
        site = Site.find_for_request(request) if request else None
        return self.filter(is_public=True, site=site) if site else self.none()


class Talk(models.Model):
    title = models.CharField(max_length=100)
    seats = models.PositiveIntegerField()
    is_public = models.BooleanField(default=False)
    site = models.ForeignKey(Site, models.PROTECT, null=True, related_name="+")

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
