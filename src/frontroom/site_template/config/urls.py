from django.contrib import admin

from frontroom.urls import site_patterns

admin.site.site_header = admin.site.site_title = "__NAME__"

urlpatterns = [
    # Pages of your own, such as the one of a single record. Wagtail answers everything that's
    # left, so they come first.
    *site_patterns(admin.site),
]
