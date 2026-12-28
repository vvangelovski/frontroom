from django.contrib import admin
from django.urls import include, path
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.documents import urls as wagtaildocs_urls

from school.desk import desk
from talks import views

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("desk/", desk.urls),
    path("admin/", include(wagtailadmin_urls)),
    path("documents/", include(wagtaildocs_urls)),
    path("talks/", views.book_talk, name="talks"),
    path("", include(wagtail_urls)),
]
