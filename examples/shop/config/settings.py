"""Settings for Mild Panic, for a computer of your own. See the README before it goes public."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ.get("SECRET_KEY", "for-this-computer-only")
DEBUG = os.environ.get("DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
ROOT_URLCONF = "config.urls"
USE_TZ = True
TIME_ZONE = "Europe/Ljubljana"
LANGUAGE_CODE = "en-gb"
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
DEFAULT_FROM_EMAIL = "Mild Panic <hello@mildpanic.example.com>"
# Prints them. Another backend sends them.
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Without a key, a page that only pretends takes the payments. See shop/payments.py.
STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
# On every label, and where people collect their orders.
SHOP_ADDRESS = "Fermentation Lane 9, 2000 Maribor, Slovenia"

INSTALLED_APPS = [
    # The order matters: a site's templates win from Frontroom's, and those from Wagtail's.
    "website",
    "shop",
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
            # In a file, so that the tests with many people at once have a connection each.
            "TEST": {"NAME": BASE_DIR / "test.sqlite3"},
        }
    }

WAGTAIL_SITE_NAME = "Mild Panic"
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
    "DATA_LABEL": "Shop",
}
BACKROOM = {
    "ACCENT": "#9c1f4f",
    "SIDEBAR_COLOR": "#3a0a20",
    "LOGO": "website/logo.svg",
    "STYLES": [
        "frontroom/backroom-theme.css",
        # Light or dark, as this person chose in Wagtail. See frontroom/views.py.
        "/look.css",
        "shop/backroom.css",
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
            "title": "Shop",
            "items": [
                "shop.Order",
                "shop.Batch",
                "shop.Product",
                "shop.Ingredient",
                "shop.Notice",
                "shop.Zone",
            ],
        },
        {"title": "Access", "items": ["auth.User", "auth.Group"]},
    ],
    "HOME": "shop.dashboard.home",
}
