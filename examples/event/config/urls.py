from django.contrib import admin
from django.urls import path

from frontroom.urls import site_patterns
from website import views

admin.site.site_header = admin.site.site_title = "Small Web Days"

urlpatterns = [
    # Pages of your own, such as the one of a single record. Wagtail answers everything that's
    # left, so they come first.
    path("sessions/<slug:slug>/", views.session, name="session"),
    path("speakers/<slug:slug>/", views.speaker, name="speaker"),
    path("tickets/<uuid:code>/", views.ticket, name="ticket"),
    path("sold-out/", views.sold_out, name="sold_out"),
    *site_patterns(admin.site),
]
