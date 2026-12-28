from django.contrib import admin
from django.urls import path

from frontroom.urls import site_patterns
from website import views

admin.site.site_header = admin.site.site_title = "Cowlick"
admin.site.index_title = "The day"

urlpatterns = [
    path("book/<slug:slug>/", views.book, name="book"),
    path("bookings/<str:code>/", views.booking, name="booking"),
    path("bookings/<str:code>/move/", views.move, name="move"),
    # Wagtail answers everything that's left, so the pages above come first.
    *site_patterns(admin.site),
]
