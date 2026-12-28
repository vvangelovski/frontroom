"""Settings for Sandhaven Stays, for a computer of your own. See the README before it goes public."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ.get("SECRET_KEY", "for-this-computer-only")
DEBUG = os.environ.get("DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
ROOT_URLCONF = "config.urls"
USE_TZ = True
TIME_ZONE = "Europe/Lisbon"
LANGUAGE_CODE = "en-gb"
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

INSTALLED_APPS = [
    # The order matters: a site's templates win from Frontroom's, and those from Wagtail's.
    "website",
    "homes",
    "frontroom",
    "backroom",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "wagtail.sites",
    "wagtail.users",
    "wagtail.snippets",
    "wagtail.documents",
    "wagtail.images",
    "wagtail.search",  # This is modelsearch too. Naming both breaks saving a page.
    "wagtail.admin",
    "wagtail",
    "modelcluster",
    "taggit",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        # Two people saving at once wait for each other, instead of getting an error.
        "OPTIONS": {"transaction_mode": "IMMEDIATE"},
    }
}
if "PGDATABASE" in os.environ:
    INSTALLED_APPS += ["django.contrib.postgres"]  # Wagtail's search needs it there.
    # With psycopg installed. PGHOST, PGUSER and PGPASSWORD count too, as in psql.
    DATABASES["default"] = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ["PGDATABASE"],
    }

WAGTAIL_SITE_NAME = "Sandhaven Stays"
WAGTAILADMIN_BASE_URL = "http://localhost:8000"
# Both ask other servers from the browser.
WAGTAIL_ENABLE_UPDATE_CHECK = False
WAGTAIL_GRAVATAR_PROVIDER_URL = None

FRONTROOM = {
    "STYLES": ["website/site.css"],
    "ICON": "website/icon.svg",
    # In Wagtail's sidebar.
    "MARK": "website/mark.svg",
    # The link to Backroom in Wagtail's menu.
    "DATA_LABEL": "Homes and bookings",
}
BACKROOM = {
    "HOME": "homes.dashboard.home",
    "ACCENT": "#0a7c78",
    "SIDEBAR_COLOR": "#302161",
    "LOGO": "website/logo.svg",
    "STYLES": [
        "homes/homes.css",
        "frontroom/backroom-theme.css",
        # Light or dark, as this person chose in Wagtail. See frontroom/views.py.
        "/look.css",
    ],
    "SIDEBAR": [
        {
            "title": "Website",
            "items": [
                {
                    "label": "Pages and content",
                    "url": "/cms/",
                    "icon": "globe",
                    "permission": "wagtailadmin.access_admin",
                },
            ],
        },
        {"title": "Letting", "items": ["homes.Booking", "homes.Guest", "homes.Cleaning"]},
        {"title": "Homes", "items": ["homes.Home", "homes.Owner", "homes.Amenity"]},
        {"title": "Access", "items": ["auth.User", "auth.Group"]},
    ],
}
