from django.contrib import admin
from django.urls import path

from frontroom.urls import site_patterns
from website import views

admin.site.site_header = admin.site.site_title = "Mild Panic"
admin.site.index_title = "Today"

urlpatterns = [
    path("sauces/<slug:slug>/", views.product, name="product"),
    path("basket/", views.basket, name="basket"),
    path("checkout/", views.checkout, name="checkout"),
    path("orders/<str:code>/", views.order, name="order"),
    path("orders/<str:code>/paid/", views.paid, name="paid"),
    path("orders/<str:code>/pretend/", views.pretend, name="pretend"),
    path("payments/stripe/", views.stripe_message, name="stripe"),
    # Wagtail answers everything that's left, so the pages above come first.
    *site_patterns(admin.site),
]
