"""Pages at /cms/ (Wagtail), data at /data/ (Backroom), and the website everywhere else."""

from backroom import site_urls
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from django.views.generic import RedirectView
from taggit.models import Tag
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.documents import get_document_model
from wagtail.documents import urls as wagtaildocs_urls
from wagtail.images import get_image_model

from .views import LoginView, look


def site_patterns(site):
    site.site_url = "/"
    # These add themselves to Django's admin too. Wagtail has better pages for them.
    for model in [get_document_model(), get_image_model(), Tag]:
        if site.is_registered(model):
            site.unregister(model)
    return [
        # One login for both. It decides where each person goes.
        path("cms/login/", LoginView.as_view()),
        path(
            "data/login/",
            RedirectView.as_view(pattern_name="wagtailadmin_login", query_string=True),
        ),
        path("look.css", look),
        path("cms/", include(wagtailadmin_urls)),
        path("data/", site_urls(site)),
        path("documents/", include(wagtaildocs_urls)),
        *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),
        path("", include(wagtail_urls)),
    ]
