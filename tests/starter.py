"""
The site that ``wagtail start`` makes, in an environment of its own, goes through docs/existing-site.md. Frontroom comes as
a wheel built from this checkout, and ``pip uninstall`` takes it out. Needs ``build`` and a network. Arguments go on to pip,
such as "Django~=5.2.0".
"""

import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import venv
from pathlib import Path

import test_hosts  # This one also makes lifecycle.py found.
from lifecycle import DIFFS, UPDATE, URLS, Host

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = """
import platform, sqlite3, backroom, django, frontroom, wagtail
from importlib.metadata import version
print("Python", platform.python_version(), "Django", django.__version__, "Wagtail", wagtail.__version__,
      "Backroom", version("django-backroom"), "Frontroom", version("frontroom"), "SQLite", sqlite3.sqlite_version)
print(frontroom.__file__)
"""


def run(*command, folder=ROOT):
    command = [str(part) for part in command]
    # Nothing of the checkout may help.
    clean = {name: value for name, value in os.environ.items() if not name.startswith("PYTHON")}
    done = subprocess.run(command, cwd=folder, env=clean, capture_output=True, text=True)
    if done.returncode:
        raise AssertionError(f"{' '.join(command)}\n{done.stdout}\n{done.stderr}")
    return done.stdout


class Starter(Host):
    settings = "school/settings/base.py"

    def __init__(self, place, wheel):
        venv.create(place / "env", with_pip=True)
        self.programs, self.wheel = place / "env/bin", wheel
        run(self.programs / "pip", "install", "--quiet", "wagtail", *sys.argv[1:], folder=place)
        site = place / "site"
        site.mkdir()
        run(self.programs / "wagtail", "start", "school", site, folder=place)
        super().__init__(site, "starter", python=str(self.programs / "python"), base=None)
        self.manage("test", "home")  # The tests that it brings along.
        self.write_what_schools_have()
        self.before = self.read()

    def write_what_schools_have(self):
        """An app with a form that works, and text on the pages. No line of it is about Frontroom."""
        theirs = ROOT / "tests/existing_site"
        shutil.copytree(
            theirs / "talks", self.folder / "talks", ignore=shutil.ignore_patterns("__pycache__")
        )
        shutil.copyfile(theirs / "home/models.py", self.folder / "home/models.py")
        body = (theirs / "home/templates/home/home_page.html").read_text(encoding="utf-8")
        body = body.split("{% block content %}")[1].split("{% endblock %}")[0]
        self.edit(
            "home/templates/home/home_page.html",
            ("{% load static %}", "{% load static wagtailcore_tags %}"),
            ("{% block content %}", "{% block content %}" + body),
        )
        self.edit(self.settings, ('    "home",\n', '    "home",\n    "talks",\n'))
        search = '    path("search/", search_views.search, name="search"),\n'
        self.edit(
            URLS,
            (search, search + '    path("talks/", views.book_talk, name="talks"),\n'),
            (
                "import views as search_views\n",
                "import views as search_views\nfrom talks import views\n",
            ),
        )

    def edit(self, name, *changes):
        path = self.folder / name
        text = path.read_text(encoding="utf-8")
        for old, new in changes:
            if text.count(old) != 1:
                raise AssertionError(f"{name} has {text.count(old)} times {old!r}")
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")

    def added(self, name):
        """The lines that the guide adds to a file, for one that looks different here."""
        lines = [line[1:] for line in DIFFS[name].splitlines()[2:] if line.startswith("+")]
        return "\n".join(lines) + "\n"

    def add_block(self):
        run(self.programs / "pip", "install", "--quiet", self.wheel, folder=self.folder)
        said = run(self.programs / "python", "-c", VERSIONS, folder=self.folder)
        print(said.splitlines()[0], flush=True)
        if not Path(said.splitlines()[1]).is_relative_to(self.programs.parent.resolve()):
            raise AssertionError(f"That's another one: {said}")
        apps = self.added("school/settings.py")
        self.edit(self.settings, ('    "talks",\n', f'    "talks",\n{apps}'))
        for name in ["talks/forms.py", "talks/blocks.py", "home/models.py"]:
            self.apply(DIFFS[name])
        self.apply(DIFFS["talks/templates/talks/blocks/talks.html"])
        lines = DIFFS["home/templates/home/home_page.html"].splitlines()
        [old] = [line[1:] for line in lines if line.startswith("-{% if")]
        [new] = [line[1:] for line in lines if line.startswith("+{% if")]
        self.edit(
            "home/templates/home/home_page.html",
            (old, new),
            ("{% load static wagtailcore_tags %}", "{% load static wagtailcore_tags frontroom %}"),
        )
        styles = self.folder / "school/static/css/school.css"
        styles.write_text(self.added("school/static/css/school.css"), encoding="utf-8")
        self.steps(*UPDATE)

    def add_backroom(self):
        self.edit(
            URLS,
            (
                "from django.contrib import admin\n",
                "from django.contrib import admin\nfrom backroom import site_urls\n",
            ),
            ("admin.site.urls", "site_urls(admin.site)"),
        )
        self.steps(*UPDATE)

    def uninstall(self):
        run(self.programs / "pip", "uninstall", "--yes", "frontroom", "django-backroom")
        run(self.programs / "pip", "check")
        for name in ["frontroom", "backroom"]:
            run(
                self.programs / "python",
                "-c",
                f"import importlib.util as u; assert not u.find_spec({name!r})",
                folder=self.folder,
            )

    def look_over(self):
        """With a real server, which also gives the files of each app."""
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        command = [self.python, "manage.py", "runserver", "--noreload", str(port)]
        quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        server = subprocess.Popen(command, cwd=self.folder, env=self.environment, **quiet)
        try:
            for path in ["/", "/about/", "/talks/", "/admin/login/", "/django-admin/login/"]:
                page = self.fetch(f"http://localhost:{port}{path}")
                files = set(re.findall(r'(?:href|src)="(/static/[^"?]+)', page))
                if not files:
                    raise AssertionError(f"{path} has no styles")
                for name in files:
                    self.fetch(f"http://localhost:{port}{name}")
        finally:
            server.terminate()
            server.wait()

    def fetch(self, address):
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for _ in range(150):
            try:
                with direct.open(address, timeout=30) as answer:
                    return answer.read().decode(errors="replace")
            except urllib.error.HTTPError as error:
                raise AssertionError(f"{address}: {error}") from error
            except (ConnectionError, urllib.error.URLError):
                time.sleep(0.2)  # It's still starting.
        raise AssertionError(f"{address} doesn't answer")


class StarterTests(test_hosts.GoingThrough):
    def test_in_and_out_again(self):
        place = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        run(sys.executable, "-m", "build", "--wheel", "--outdir", place / "wheel", ROOT)
        [wheel] = (place / "wheel").glob("*.whl")
        host = Starter(place, wheel)
        self.go_through(host)
        print(f"starter: {host.count} checks", flush=True)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
