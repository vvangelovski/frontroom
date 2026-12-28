from django.contrib import admin
from django.urls import path

from dining import screens
from frontroom.urls import site_patterns
from website import views

admin.site.site_header = admin.site.site_title = "Long Pepper"
admin.site.index_title = "Today"

urlpatterns = [
    # For guests.
    path("at/", views.restaurants, name="restaurants"),
    path("at/<slug:slug>/", views.menu, name="branch"),
    path("at/<slug:slug>/basket/", views.basket),
    path("at/<slug:slug>/order/", views.order),
    path("t/<str:code>/", views.menu, name="table"),  # In the QR codes, so it's short.
    path("t/<str:code>/basket/", views.basket),
    path("t/<str:code>/order/", views.order),
    path("t/<str:code>/call/", views.call),
    path("orders/<str:code>/", views.progress, name="order"),
    # For staff.
    path("service/", screens.choose, name="service"),
    path("service/cards/", screens.choose_cards, name="choose_cards"),
    path("service/<slug:slug>/kitchen/", screens.kitchen, name="kitchen"),
    path("service/<slug:slug>/floor/", screens.floor, name="floor"),
    path("service/<slug:slug>/cards/", screens.cards, name="cards"),
    path("service/<slug:slug>/do/", screens.do, name="do"),
    # Wagtail answers everything that's left, so the ones above come first.
    *site_patterns(admin.site),
]
