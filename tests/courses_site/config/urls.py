from django.contrib import admin
from django.urls import path

from frontroom.urls import site_patterns
from website.views import receipt

urlpatterns = [
    path("receipt/<uuid:code>/", receipt, name="receipt"),
    *site_patterns(admin.site),
]
