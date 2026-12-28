"""Settings for Long Pepper, for a computer of your own. See the README before it goes public."""

import os
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
# The database and the pictures. Another empty folder is a fresh start that deletes nothing.
DATA_DIR = Path(os.environ.get("DATA_DIR", BASE_DIR)).resolve()
SECRET_KEY = os.environ.get("SECRET_KEY", "for-this-computer-only")
DEBUG = os.environ.get("DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
ROOT_URLCONF = "config.urls"
USE_TZ = True
TIME_ZONE = "Europe/Skopje"
LANGUAGE_CODE = "en-gb"
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = DATA_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

INSTALLED_APPS = [
    # The order matters: a site's templates win from Frontroom's, and those from Wagtail's.
    "website",
    "dining",
    "live",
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
        "NAME": DATA_DIR / "db.sqlite3",
        # Two people saving at once wait for each other, instead of getting an error.
        "OPTIONS": {"transaction_mode": "IMMEDIATE"},
        # The browser tests ask many things at once, and one shared in memory can't do that.
        "TEST": {"NAME": Path(tempfile.gettempdir()) / f"test-{os.getpid()}.sqlite3"},
    }
}
if os.environ.get("PGDATABASE"):
    INSTALLED_APPS.append("django.contrib.postgres")  # Wagtail's search needs it there.
    # With psycopg installed. The address, name and password come from PG* variables too.
    DATABASES["default"] = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ["PGDATABASE"],
    }
LOGIN_URL = "wagtailadmin_login"

WAGTAIL_SITE_NAME = "Long Pepper"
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
    "DATA_LABEL": "Restaurant",
}
RESTAURANT = {
    "MONEY": "€{}",
}
BACKROOM = {
    "ACCENT": "#1d6b45",
    "SIDEBAR_COLOR": "accent",
    "HOME": "dining.dashboard.home",
    "LOGO": "website/logo.svg",
    "STYLES": [
        "frontroom/backroom-theme.css",
        # Light or dark, as this person chose in Wagtail. See frontroom/views.py.
        "/look.css",
        "website/backroom.css",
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
            "title": "Service",
            "items": [
                {
                    "label": "Kitchen and tables",
                    "url": "/service/",
                    "icon": "bell",
                    "permission": "dining.dashboard:may_see_screens",
                },
                "dining.Order",
                "dining.Sitting",
            ],
        },
        {
            "title": "Menu",
            "items": ["dining.MenuItem", "dining.Dish", "dining.Section"],
        },
        {"title": "Restaurants", "items": ["dining.Branch", "dining.Table"]},
        {"title": "Access", "items": ["auth.User", "auth.Group"]},
    ],
}
