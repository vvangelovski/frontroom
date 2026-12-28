"""``frontroom demo``: that it keeps to its folder, and the walkthrough that it prints."""

import contextlib
import io
import os
import re
import shutil
import signal
import socket
import sqlite3
import sys
import tempfile
import time
import tomllib
import unittest
import urllib.request
from pathlib import Path
from unittest import mock, skipIf, skipUnless

from demo import Demo

from frontroom import demos
from frontroom.cli import main
from frontroom.demos.server import WrongDatabase, check_databases

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None

ROOT = Path(__file__).resolve().parents[1]
COMMAND = [sys.executable, "-m", "frontroom", "demo", "restaurant"]


def look(address):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(address, timeout=30) as answer:
        return answer.read().decode()


class LauncherTests(unittest.TestCase):
    def refuse(self, *args):
        with contextlib.redirect_stderr(io.StringIO()) as said, self.assertRaises(SystemExit) as no:
            main(["demo", *args])
        return f"{no.exception} {said.getvalue()}"

    def test_only_its_own_database(self):
        sqlite = "django.db.backends.sqlite3"
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        good = {"ENGINE": sqlite, "NAME": folder / "db.sqlite3"}
        check_databases({"default": good}, folder)
        (folder / "elsewhere.sqlite3").touch()
        (folder / "inside").mkdir()
        (folder / "inside/db.sqlite3").symlink_to(folder / "elsewhere.sqlite3")
        for databases in [
            {},
            {"default": {"ENGINE": "django.db.backends.postgresql", "NAME": good["NAME"]}},
            {"default": good, "other": {"ENGINE": "django.db.backends.mysql", "NAME": "shop"}},
            {"default": good, "other": {"ENGINE": sqlite, "NAME": "/srv/real.sqlite3"}},
            {"default": {"ENGINE": sqlite, "NAME": "db.sqlite3"}},
            {"default": {"ENGINE": sqlite, "NAME": ":memory:"}},
            {"default": {"ENGINE": sqlite, "NAME": f"file:{folder}/db.sqlite3"}},
            {"default": {"ENGINE": sqlite}},
        ]:
            with self.subTest(databases=databases), self.assertRaises(WrongDatabase):
                check_databases(databases, folder)
        with self.assertRaises(WrongDatabase):  # A link that leads out.
            check_databases({"default": {**good, "NAME": folder / "inside/db.sqlite3"}}, folder)

    def test_what_is_missing(self):
        """It says how to get it, and installs nothing by itself."""
        with (
            mock.patch("importlib.util.find_spec", return_value=None),
            mock.patch("tempfile.mkdtemp") as make,
        ):
            said = self.refuse("restaurant")
        self.assertIn(f'"{sys.executable}" -m pip install "segno>=1.6,<2"', said)
        make.assert_not_called()

    def test_the_extra_has_the_same(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        needs = {package for needed in demos.NEEDS.values() for package in needed.values()}
        self.assertEqual(set(project["optional-dependencies"]["demo"]), needs)

    def test_a_port_that_is_taken(self):
        with socket.socket() as other, mock.patch("tempfile.mkdtemp") as make:
            other.bind(("127.0.0.1", 0))
            other.listen()
            port = other.getsockname()[1]
            self.assertIn(f"Port {port} is taken", self.refuse("restaurant", "--port", str(port)))
            with mock.patch.object(demos, "FIRST_PORT", port):
                self.assertGreater(demos.choose_port(None), port)
            make.assert_not_called()
        self.assertIn("65535", self.refuse("restaurant", "--port", "0"))

    def test_a_site_that_does_not_start(self):
        """It says why, soon, and leaves nothing."""
        place = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (place / "restaurant/config").mkdir(parents=True)
        (place / "restaurant/demo.py").touch()
        (place / "restaurant/config/settings.py").write_text("raise RuntimeError('No peppers')")
        self.addCleanup(signal.signal, signal.SIGINT, signal.getsignal(signal.SIGINT))
        self.addCleanup(signal.signal, signal.SIGTERM, signal.getsignal(signal.SIGTERM))
        with (
            mock.patch.object(demos, "PLACES", [place]),
            mock.patch.object(demos, "SECONDS_TO_START", 20),
            contextlib.redirect_stdout(io.StringIO()) as said,
        ):
            self.assertIn("RuntimeError: No peppers", self.refuse("restaurant"))
        self.assertFalse(Path(re.search(r"in (\S+)\. ", said.getvalue())[1]).exists())

    @skipIf(os.name == "nt", "Signals are different there")
    def test_two_at_once_beside_a_real_project(self):
        """The shell of somebody who works on something else, with a database that must stay as it is."""
        mine = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ["db.sqlite3", "media/cat.jpg"]:
            (mine / name).parent.mkdir(exist_ok=True)
            (mine / name).write_text("precious")
        for name in ["config", "dining", "demo"]:
            (mine / f"{name}.py").write_text("raise SystemExit('the wrong one')")
        database = self.enterContext(socket.socket())
        database.bind(("127.0.0.1", 0))
        database.listen()
        port = str(database.getsockname()[1])
        opened = Path(self.enterContext(tempfile.TemporaryDirectory())) / "opened"
        browser = opened.with_name("browser")
        browser.write_text(f'#!/bin/sh\necho "$1" >> "{opened}"\n')
        browser.chmod(0o755)
        shell = {
            "PGDATABASE": "precious",
            "PGHOST": "127.0.0.1",
            "PGPORT": port,
            "PGUSER": "me",
            "DATABASE_URL": f"postgres://me@127.0.0.1:{port}/precious",
            "DATA_DIR": str(mine),
            "DJANGO_SETTINGS_MODULE": "config",
            "ALLOWED_HOSTS": "*",
            "EMAIL_HOST": "127.0.0.1",
            "EMAIL_PORT": port,
            "BROWSER": f"{browser} %s",
        }
        # The package has to be found, also if it isn't installed.
        paths = os.pathsep.join([str(ROOT / "src"), str(mine)])
        shell = {**os.environ, **shell, "PYTHONPATH": paths}
        first = Demo(*COMMAND, "--open", folder=mine, env=shell)
        self.addCleanup(first.program.kill)
        time.sleep(1)  # So that they don't look for a port at the same moment.
        second_port = demos.choose_port(None) + 7
        second = Demo(*COMMAND, "--port", str(second_port), folder=mine, env=os.environ)
        self.addCleanup(second.program.kill)
        first.wait_until_open()
        second.wait_until_open()
        self.addCleanup(shutil.rmtree, second.folder, ignore_errors=True)

        self.assertNotEqual(first.folder, second.folder)
        self.assertNotEqual(first.address, second.address)
        for one in (first, second):
            self.assertEqual(Path(one.folder).stat().st_mode & 0o777, 0o700)
            self.assertIn("Coffee", look(one.guest))
            self.assertIn("password", look(one.kitchen))
            self.assertTrue((Path(one.folder) / "db.sqlite3").is_file())
        # Nobody tried to reach the other project's database, and its files are as they were.
        database.settimeout(0)
        with self.assertRaises(BlockingIOError):
            database.accept()
        names = sorted(str(path.relative_to(mine)) for path in mine.rglob("*") if path.is_file())
        self.assertEqual(
            names, ["config.py", "db.sqlite3", "demo.py", "dining.py", "media/cat.jpg"]
        )
        self.assertEqual((mine / "db.sqlite3").read_text(), "precious")

        self.assertEqual(first.stop(), 0)
        self.assertEqual(opened.read_text().split(), [first.kitchen])
        self.assertFalse(Path(first.folder).exists())
        self.assertIn("Coffee", look(second.guest))
        # Killed, it can't clean up. But no server may stay behind.
        second.stop(signal.SIGKILL)
        for _ in range(50):
            try:
                look(second.guest)
            except OSError:
                break
            time.sleep(0.1)
        else:
            self.fail("The server is still there.")

    @skipIf(os.name == "nt", "Signals are different there")
    def test_stopped_before_it_is_open(self):
        demo = Demo(*COMMAND, folder=tempfile.gettempdir())
        self.addCleanup(demo.program.kill)
        line = demo.program.stdout.readline()
        folder = Path(re.search(r"in (\S+)\. ", line)[1])
        while not (folder / "db.sqlite3").exists():
            time.sleep(0.1)
        self.assertEqual(demo.stop(signal.SIGTERM), 0)
        self.assertFalse(folder.exists())


@skipUnless(sync_playwright, "needs Playwright")
class BrowserTests(unittest.TestCase):
    """What the demo tells people to do, step by step."""

    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.demo = Demo(*COMMAND, folder=folder)
        self.addCleanup(self.demo.stop)
        self.demo.wait_until_open()
        self.play = self.enterContext(sync_playwright())
        browser = self.play.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        self.addCleanup(browser.close)
        self.errors = []
        self.windows = []
        for _ in range(2):  # Two contexts share no cookies, like a private window.
            window = browser.new_context().new_page()
            window.set_default_timeout(10_000)
            window.on("pageerror", lambda error: self.errors.append(str(error)))
            self.windows.append(window)

    def orders(self):
        """What's stored, from outside of the site."""
        with contextlib.closing(sqlite3.connect(Path(self.demo.folder) / "db.sqlite3")) as database:
            return database.execute(
                "SELECT o.number, o.status, group_concat(l.name) FROM dining_order o "
                "JOIN dining_orderline l ON l.order_id = o.id GROUP BY o.id ORDER BY o.id"
            ).fetchall()

    def test_the_walkthrough(self):
        kitchen, guest = self.windows
        before = self.orders()
        kitchen.goto(self.demo.kitchen)
        kitchen.fill("[name=username]", "mill-manager")
        kitchen.fill("[name=password]", "example")
        kitchen.click("button[type=submit]")
        kitchen.wait_for_url(self.demo.kitchen)
        guest.goto(self.demo.guest)
        expect(guest.locator("h1")).to_contain_text("Table 4")

        begun = time.monotonic()
        guest.get_by_role("button", name="Add Coffee").click()
        guest.get_by_role("link", name="Check and send").click()
        guest.get_by_role("button", name="Send to the kitchen").click()
        expect(guest.locator("#messages")).to_contain_text("is at the kitchen")
        [(number, status, lines)] = self.orders()[len(before) :]
        self.assertEqual((status, lines), ("new", "Coffee"))

        ticket = kitchen.locator(
            "[id^=order-]", has_text=re.compile(rf"\b{number}\b.*Coffee", re.S)
        )
        expect(ticket).to_have_count(1)
        print(f"\nIn the kitchen {time.monotonic() - begun:.1f} s after the first press.")
        mine = guest.locator(".sent li", has_text=f"Order {number}")
        for button, status, words in [
            ("Start", "cooking", "Being cooked"),
            ("Ready", "ready", "Ready"),
        ]:
            ticket.get_by_role("button", name=button).click()
            expect(mine).to_contain_text(words)
            self.assertEqual(self.orders()[-1], (number, status, "Coffee"))

        guest.get_by_role("button", name="Add Shopska").click()
        guest.get_by_role("link", name="Check and send").click()
        kitchen.locator(".stock").get_by_role("button", name="Shopska").click()
        expect(kitchen.locator(".stock").get_by_role("button", name="Shopska")).to_contain_text(
            "Sold out"
        )
        guest.get_by_role("button", name="Send to the kitchen").click()
        expect(guest.locator("#messages")).to_contain_text("Just sold out: Shopska")
        self.assertEqual(len(self.orders()), len(before) + 1)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
