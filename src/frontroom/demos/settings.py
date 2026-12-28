"""The settings of an example, with everything that it writes in the folder of this demo."""

import json
import os
import secrets
from pathlib import Path

DEMO = json.loads(os.environ["FRONTROOM_DEMO"])
FOLDER = Path(DEMO["folder"])
os.environ["DATA_DIR"] = str(FOLDER)

from config.settings import *  # noqa: E402, F403

FRONTROOM_DEMO = True  # "check --deploy" refuses these settings.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": FOLDER / "db.sqlite3",
        # Two people saving at once wait for each other, instead of getting an error.
        "OPTIONS": {"transaction_mode": "IMMEDIATE"},
    }
}
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
MEDIA_ROOT = FOLDER / "media"
STATIC_ROOT = FOLDER / "static"
EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
EMAIL_FILE_PATH = FOLDER / "mail"
SECRET_KEY = secrets.token_urlsafe(50)
# The accounts have a password that everyone knows, so this is for this computer only.
DEBUG = True
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
WAGTAILADMIN_BASE_URL = f"http://127.0.0.1:{DEMO['port']}"
# Browsers don't keep the cookies of two ports apart. This way nobody is logged out of another site.
SESSION_COOKIE_NAME = f"demo{DEMO['port']}_session"
CSRF_COOKIE_NAME = f"demo{DEMO['port']}_csrf"
