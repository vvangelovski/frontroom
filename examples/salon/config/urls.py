from django.contrib import admin
from django.contrib.auth.views import LogoutView
from django.urls import path

from frontroom.urls import site_patterns
from website import views

admin.site.site_header = admin.site.site_title = "Cowlick"
admin.site.index_title = "The day"

urlpatterns = [
    path("book/<slug:slug>/", views.book, name="book"),
    # Wagtail's own is only for people who may see its admin. Customers would stay signed in.
    path("sign-out/", LogoutView.as_view(next_page="/"), name="sign_out"),
    path("appointment/link/", views.ask_link, name="ask_link"),
    path("appointment/link/<str:secret>/", views.open_link, name="open_link"),
    # From before there were links that end. They go on working.
    path("bookings/<str:code>/", views.booking, name="booking"),
    path("bookings/<str:code>/move/", views.move, name="move"),
    # Wagtail answers everything that's left, so the pages above come first.
    *site_patterns(admin.site),
]
