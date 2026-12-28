"""
Start a site::

    frontroom new ~/sites/mends --name "Town Mends" --data places --data-label "Places"

With --copy-app, the data app is a copy of one that exists, admin.py included.
"""

import argparse
import keyword
import re
import shutil
import sys
from pathlib import Path

from . import __version__

TEMPLATE = Path(__file__).resolve().parent / "site_template"
# What the template has names in. Anything else is copied as it is.
TEXT = {".py", ".html", ".css", ".js", ".md", ".txt", ".svg"}
TAKEN = {"backroom", "config", "data", "django", "frontroom", "wagtail", "website"}
CLUTTER = shutil.ignore_patterns("__pycache__", "*.pyc", "db.sqlite3*", "media")


def main(args=None):
    parser = argparse.ArgumentParser(
        prog="frontroom", description="Websites with Wagtail and Django Backroom."
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(required=True, metavar="COMMAND")
    new = commands.add_parser("new", help="start a site in a new folder")
    new.add_argument("folder", type=Path, help="a folder that's new or empty")
    new.add_argument("--name", required=True, help="what the site is called")
    new.add_argument("--data", required=True, help="the app with the models")
    new.add_argument("--data-label", default="Data", help="the link in Wagtail's menu")
    new.add_argument("--time-zone", default="UTC", help="such as Europe/Lisbon")
    new.add_argument("--copy-app", type=Path, help="an app to copy, instead of a new one")
    given = parser.parse_args(args)

    if not re.fullmatch(r"[a-z][a-z0-9_]*", given.data):
        new.error("--data has to be a Python name in lower case")
    if given.data in TAKEN | sys.stdlib_module_names or keyword.iskeyword(given.data):
        new.error(f"--data can't be {given.data}: that name is taken")
    if re.search(r'["\\<>&{}\n]', given.name + given.data_label):
        new.error("names can't have any of \" \\ < > & { }")
    if not re.fullmatch(r"[A-Za-z0-9_+/-]+", given.time_zone):
        new.error("--time-zone has to be a name such as Europe/Lisbon")
    if given.copy_app and not (given.copy_app / "models.py").is_file():
        new.error(f"{given.copy_app} isn't an app: it has no models.py")
    if given.folder.exists() and (not given.folder.is_dir() or any(given.folder.iterdir())):
        new.error(f"{given.folder} exists and isn't an empty folder")
    make_site(given)


def make_site(given):
    shutil.copytree(TEMPLATE, given.folder, ignore=CLUTTER, dirs_exist_ok=True)
    values = {
        "__NAME__": given.name,
        "__DATA_LABEL__": given.data_label,
        "__DATA__": given.data,
        "__TIME_ZONE__": given.time_zone,
        # Without a width, the logo doesn't show in Backroom on a phone.
        "__LOGO_WIDTH__": str(52 + 10 * len(given.name)),
    }
    for path in given.folder.rglob("*"):
        if path.is_file() and path.suffix in TEXT:
            text = path.read_text(encoding="utf-8")
            for old, new in values.items():
                text = text.replace(old, new)
            path.write_text(text, encoding="utf-8")

    app = given.folder / given.data
    if given.copy_app:
        shutil.copytree(given.copy_app, app, ignore=CLUTTER)
    else:
        for part in ["", "migrations", "management", "management/commands"]:
            (app / part).mkdir(parents=True, exist_ok=True)
            (app / part / "__init__.py").touch()
        (app / "models.py").write_text("from django.db import models  # noqa: F401\n")
        (app / "admin.py").write_text("from django.contrib import admin  # noqa: F401\n")
    print(f"""Made {given.folder}. To see it, go there and run:

    python -m venv .venv
    . .venv/bin/activate          # on Windows: .venv\\Scripts\\activate
    pip install -r requirements.txt
    python manage.py makemigrations
    python manage.py migrate
    python manage.py seed_website
    python manage.py runserver

Then fill in SPEC.md, and go on with {given.data}/models.py.""")
