from django.contrib import admin
from django.urls import path

from frontroom.urls import site_patterns
from website.views import place

admin.site.site_header = admin.site.site_title = "Skopje Mends"

urlpatterns = [
    # Pages of your own, such as the one of a single record. Wagtail answers everything that's
    # left, so they come first.
    path("places/<slug:slug>/", place, name="place"),
    *site_patterns(admin.site),
]
