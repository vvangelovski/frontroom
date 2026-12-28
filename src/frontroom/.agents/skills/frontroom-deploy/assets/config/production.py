"""
The settings on a server. ``config.settings`` stays as it is, for your own computer.

What differs between servers, and every secret, comes from the file ``site.env``. ``deploy/site
init`` writes it. It holds lines such as ``EMAIL_HOST=smtp.example.org``, without quotes: all that
comes after the first ``=`` is the value.
"""

import os
from pathlib import Path

import django
from config.settings import *  # noqa: F403
from config.settings import INSTALLED_APPS, MIDDLEWARE


def read(path):
    lines = Path(path).read_text().splitlines()
    pairs = (line.split("=", 1) for line in lines if "=" in line and line[0] != "#")
    return {name.strip(): value.strip() for name, value in pairs}


# While the image is built there is no such file, and nothing in the image may be secret.
BUILDING = os.environ.get("BUILDING") == "1"
if BUILDING:
    ENV = {"DOMAIN": "building.invalid", "SECRET_KEY": "only-while-building"}
else:
    ENV = read(os.environ.get("SITE_ENV", "/run/site/site.env"))

DOMAIN = ENV["DOMAIN"]
SECRET_KEY = ENV["SECRET_KEY"]
# Only for "deploy/site seed", in a container of its own that answers nobody.
DEBUG = os.environ.get("SEEDING") == "1"
ALLOWED_HOSTS = [DOMAIN]
CSRF_TRUSTED_ORIGINS = [f"https://{DOMAIN}"]
WAGTAILADMIN_BASE_URL = f"https://{DOMAIN}"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": "db",
        "NAME": "site",
        "USER": "site",
        "PASSWORD": ENV.get("DB_PASSWORD", ""),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
    }
}
# In the database, so that all processes share it. The limit on public forms counts in it.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "django_cache",
        "TIMEOUT": 600,
        # Above this it forgets some of them, the limit too. Django's own number is 300.
        "OPTIONS": {"MAX_ENTRIES": 10_000},
    }
}

# The web server in front (deploy/Caddyfile) does https, and says so in this header. Nothing
# else can reach this process, so it can be believed.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
# Browsers remember this for as long as it says, even if https breaks. Raise it to a year
# (31536000) when the site has run well for a week.
SECURE_HSTS_SECONDS = int(ENV.get("HSTS_SECONDS") or 3600)
# Caddy leads http to https. Whether all subdomains are https is for the domain's owner to say.
SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W008", "security.W021"]

MIDDLEWARE = [
    # /readyz and /livez, for any host name and before everything else.
    "frontroom.middleware.health",
    # A number for each request, in every line of the log and in the answer.
    "frontroom.middleware.request_id",
    "config.server.visitor_address",
    MIDDLEWARE[0],
    "whitenoise.middleware.WhiteNoiseMiddleware",
    *MIDDLEWARE[1:],
]

STATIC_ROOT = "/srv/static"
MEDIA_ROOT = "/srv/media"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "config.server.StaticFiles"},
}
# Wagtail checks who may see a document, so they go through it and never straight from the
# folder. The Caddyfile refuses /media/documents/ for the same reason.
WAGTAILDOCS_SERVE_METHOD = "serve_view"

# Until there's a mail server, mails go to the log: "deploy/site logs web".
if ENV.get("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = ENV["EMAIL_HOST"]
    EMAIL_PORT = int(ENV.get("EMAIL_PORT") or 587)
    EMAIL_HOST_USER = ENV.get("EMAIL_USER", "")
    EMAIL_HOST_PASSWORD = ENV.get("EMAIL_PASSWORD", "")
    EMAIL_USE_TLS = ENV.get("EMAIL_TLS", "1") == "1"
    EMAIL_TIMEOUT = 15
else:
    # So the page to log in doesn't offer a mail that never comes.
    WAGTAIL_PASSWORD_RESET_ENABLED = False
DEFAULT_FROM_EMAIL = ENV.get("EMAIL_FROM") or f"website@{DOMAIN}"
SERVER_EMAIL = DEFAULT_FROM_EMAIL
WAGTAILADMIN_NOTIFICATION_FROM_EMAIL = DEFAULT_FROM_EMAIL
if address := ENV.get("ADMIN_EMAIL"):
    # Gets a mail for each error that a visitor runs into.
    ADMINS = [address] if django.VERSION >= (6, 0) else [("Admin", address)]

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "frontroom.middleware.RequestId"}},
    "formatters": {
        "line": {"format": "{levelname} [{request_id}] {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["request_id"],
            "formatter": "line",
        },
        "mail": {"class": "django.utils.log.AdminEmailHandler", "level": "ERROR"},
    },
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        # Without a mail server, the mail would be in the log too, hundreds of lines for each error.
        "django": {
            "handlers": ["console", "mail"] if ENV.get("EMAIL_HOST") else ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        # Programs that look for holes ask for wrong hosts all day.
        "django.security.DisallowedHost": {"handlers": [], "propagate": False},
    },
}

if "django.contrib.postgres" not in INSTALLED_APPS:
    # Wagtail's search uses PostgreSQL's own with this.
    INSTALLED_APPS = [*INSTALLED_APPS, "django.contrib.postgres"]
