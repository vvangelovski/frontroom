from backroom import site_urls
from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.urls import include, path
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.documents import urls as wagtaildocs_urls

from talks import views

urlpatterns = [
    path("django-admin/", site_urls(admin.site)),
    path("admin/", include(wagtailadmin_urls)),
    path("documents/", include(wagtaildocs_urls)),
    *i18n_patterns(
        path("talks/", views.book_talk, name="talks"),
        path("", include(wagtail_urls)),
    ),
]
