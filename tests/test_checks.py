"""``manage.py check``: silent where all is well, and one clear answer where it isn't."""

import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_existing_site import DIFFS, HERE

from frontroom.cli import main

GUIDE = (HERE.parent / "docs/checks.md").read_text(encoding="utf-8")
# What a public site needs at least, for Django and for us.
PUBLIC = """
import os
DEBUG = False
SECRET_KEY = "0123456789-abcdefghijklmnopqrstuvwxyz-0123456789-ABCDEFGHIJ"
ALLOWED_HOSTS = ["example.org"]
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_PRELOAD = SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
WAGTAILADMIN_BASE_URL = "https://example.org"
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
ADMINS = ["ada@example.org"] if __import__("django").VERSION >= (6,) else [("Ada", "ada@example.org")]
CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "c"}}
"""


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.place = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def check(self, *options, settings="", urls="", tag=("--tag", "frontroom")):
        """The ids that it names, with ``settings`` and ``urls`` added to those of the site."""
        own = "school" if (self.site / "school").exists() else "config"
        (self.site / "changed_urls.py").write_text(f"from {own}.urls import *\n{urls}\n")
        (self.site / "changed.py").write_text(
            f"from {own}.settings import *\nROOT_URLCONF = 'changed_urls'\n{settings}\n"
        )
        (self.site / "db.sqlite3").unlink(missing_ok=True)
        before = {p: p.read_bytes() for p in self.site.rglob("*") if p.suffix in (".py", ".html")}
        done = subprocess.run(
            [sys.executable, "manage.py", "check", *tag, *options],
            cwd=self.site,
            env={**os.environ, "DJANGO_SETTINGS_MODULE": "changed"},
            capture_output=True,
            text=True,
        )
        # Ours only look: no file of the site changes, and there's no database afterwards.
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        if tag:  # Without it, Django and Wagtail look at more.
            self.assertFalse((self.site / "db.sqlite3").exists())
        self.said = done.stdout + done.stderr
        self.assertNotIn("Traceback", self.said)
        found = re.findall(r"\((\w+\.[EW]\d+)\)", self.said)
        for name in found:
            if name.startswith("frontroom."):
                self.assertIn(f"checks.md#{name[10:].lower()}", self.said)
                self.assertIn(f"### {name[10:]}\n", GUIDE)
        return found

    def deploy(self, settings="", urls="", tag=("--tag", "frontroom")):
        return self.check("--deploy", settings=PUBLIC + settings, urls=urls, tag=tag)

    def make_existing(self, *leave_out):
        """The site that exists, with what docs/existing-site.md adds to it."""
        self.site = self.place / "school"
        shutil.copytree(
            HERE / "existing_site", self.site, ignore=shutil.ignore_patterns("__pycache__")
        )
        for number, diff in enumerate(DIFFS):
            if number not in leave_out:
                subprocess.run(
                    ["git", "apply", "-"], cwd=self.site, input=diff, text=True, check=True
                )

    def make_new(self):
        self.site = self.place / "new"
        with contextlib.redirect_stdout(io.StringIO()):
            main(["new", str(self.site), "--name", "New", "--data", "things"])


class ExistingSiteTests(CheckTests):
    def setUp(self):
        super().setUp()
        self.make_existing()

    def test_all_is_well(self):
        self.assertEqual(self.check(tag=()), [])
        # Its own page at an address of the bundled ones is fine here.
        urls = "from django.views import View\nurlpatterns.insert(0, path('data/', View.as_view()))"
        self.assertEqual(self.check(urls=urls), [])
        self.assertEqual(self.deploy(tag=()), [])

    def test_what_is_half_done(self):
        self.assertEqual(
            self.check(settings="TEMPLATES[0]['APP_DIRS'] = False"), ["frontroom.E001"]
        )
        self.assertEqual(self.check(urls="del urlpatterns[0]"), ["frontroom.E003"])
        page = self.site / "home/models.py"
        good = page.read_text()
        for line in ["class HomePage(Page):", "class HomePage(Page, DataPageMixin):"]:
            with self.subTest(line=line):
                page.write_text(good.replace("class HomePage(DataPageMixin, Page):", line))
                self.assertEqual(self.check(), ["frontroom.E002"])
                self.assertIn("home.HomePage", self.said)

    def test_what_django_says_itself(self):
        """So there's no check of ours for these."""
        middleware = "django.contrib.auth.middleware.AuthenticationMiddleware"
        processor = "django.template.context_processors.request"
        settings = f"MIDDLEWARE.remove('{middleware}')\n"
        settings += f"TEMPLATES[0]['OPTIONS']['context_processors'].remove('{processor}')"
        found = self.check(settings=settings, tag=())
        self.assertEqual(sorted(set(found)), ["admin.E408", "admin.W411"])

    def test_the_limit_on_public_forms(self):
        cache = "CACHES = {'default': {'BACKEND': 'django.core.cache.backends.%s'}}"
        for name in ["locmem.LocMemCache", "dummy.DummyCache"]:
            self.assertEqual(self.deploy(cache % name), ["frontroom.W101"])
        proxy = "SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')\n"
        self.assertEqual(self.deploy(proxy), ["frontroom.W102"])
        known = "MIDDLEWARE.insert(0, 'config.server.visitor_address')"
        self.assertEqual(self.deploy(proxy + known), [])
        self.assertEqual(self.check(settings=PUBLIC + proxy), [], "without --deploy")

    def test_without_a_public_form(self):
        """Then its cache and its proxy are none of our business."""
        blocks = self.site / "talks/blocks.py"
        blocks.write_text(blocks.read_text().replace("form_class", "other"))
        settings = "CACHES = {}\nUSE_X_FORWARDED_HOST = True"
        self.assertEqual(self.deploy(settings), [])

    def test_only_for_this_computer(self):
        for settings, expected in {
            "FRONTROOM_DEMO = True": "frontroom.E101",
            "SECRET_KEY = 'for-this-computer-only'": "frontroom.E102",
            "SECRET_KEY_FALLBACKS = ['for-this-computer-only']": "frontroom.E102",
            "EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'": "frontroom.W103",
            "WAGTAILADMIN_BASE_URL = 'http://localhost:8000'": "frontroom.W104",
            "ADMINS = []": "frontroom.W105",
        }.items():
            with self.subTest(settings=settings):
                self.assertEqual(self.deploy(settings), [expected])
        own = "ADMINS = []\nLOGGING = {'version': 1, 'root': {'level': 'INFO'}}"
        self.assertEqual(self.deploy(own), [])


class NewSiteTests(CheckTests):
    def setUp(self):
        super().setUp()
        self.make_new()

    def test_all_is_well(self):
        self.assertEqual(self.check(tag=()), [])
        self.assertEqual(self.deploy(), [])

    def test_another_page_at_one_of_its_addresses(self):
        taken = "from django.urls import path\nfrom django.contrib.auth.views import LogoutView\n"
        taken += "urlpatterns.insert(0, path('{}', LogoutView.as_view()))"
        for address in ["cms/", "data/", "documents/<int:n>/<str:name>", "look.css"]:
            with self.subTest(address=address):
                self.assertEqual(self.check(urls=taken.format(address)), ["frontroom.E004"])
                self.assertIn("LogoutView", self.said)
        # Next to them is fine.
        self.assertEqual(self.check(urls=taken.format("data-sheets/")), [])


del CheckTests

if __name__ == "__main__":
    unittest.main()
