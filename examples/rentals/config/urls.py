from django.contrib import admin
from django.urls import path

from frontroom.urls import site_patterns
from website import views

admin.site.site_header = admin.site.site_title = "Sandhaven Stays"

urlpatterns = [
    # Pages of your own, such as the one of a single record. Wagtail answers everything that's
    # left, so they come first.
    path("homes/<slug:slug>/", views.home, name="home"),
    path("requests/<str:token>/", views.booking_request, name="request"),
    *site_patterns(admin.site),
]
