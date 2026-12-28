"""Settings for Cowlick, for a computer of your own. See the README before it goes public."""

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
DEFAULT_FROM_EMAIL = "Cowlick <hello@cowlick.example.com>"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
# Prints them. Another backend sends them.
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

INSTALLED_APPS = [
    # The order matters: a site's templates win from Frontroom's, and those from Wagtail's.
    "website",
    "salon",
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
if "PGDATABASE" in os.environ:
    INSTALLED_APPS += ["django.contrib.postgres"]  # Wagtail's search needs it there.
    # PGHOST, PGUSER and PGPASSWORD count too, as in psql.
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ["PGDATABASE"],
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            # Two people saving at once wait for each other, instead of getting an error.
            "OPTIONS": {"transaction_mode": "IMMEDIATE"},
            # In a file, so that the tests with two people at once have two connections.
            "TEST": {"NAME": BASE_DIR / "test.sqlite3"},
        }
    }

WAGTAIL_SITE_NAME = "Cowlick"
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
    "DATA_LABEL": "Salon",
}
BACKROOM = {
    "ACCENT": "#0a6a8f",
    "SIDEBAR_COLOR": "#302161",
    "LOGO": "website/logo.svg",
    "STYLES": [
        "frontroom/backroom-theme.css",
        # Light or dark, as this person chose in Wagtail. See frontroom/views.py.
        "/look.css",
        "salon/board.css",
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
        {
            "title": "Salon",
            "items": ["salon.Booking", "salon.TimeOff", "salon.Stylist", "salon.Service"],
        },
        {"title": "Access", "items": ["auth.User", "auth.Group", "salon.AccessEntry"]},
    ],
    # The day at the salon. An open page looks every five seconds whether it's still right.
    "HOME": "salon.board.home",
    "HOME_REFRESH": 5,
    # The screen at the front desk stays on, also when nobody touches it.
    "LIVE_IDLE": None,
}
