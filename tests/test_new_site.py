import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from sites import follow_walkthrough, manage

from frontroom.cli import main


class NewSiteTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / "site"

    def new(self, name="Borrow a Drill", data="tools", *more):
        with contextlib.redirect_stdout(io.StringIO()):
            main(["new", str(self.folder), "--name", name, "--data", data, *more])

    def assert_refused(self, *args, **kwargs):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.new(*args, **kwargs)

    def test_a_new_site_passes_its_own_tests(self):
        self.new("Ana’s Bikes, d'Or", "bikes", "--time-zone", "Europe/Lisbon")
        for path in self.folder.rglob("*"):
            if path.is_file():
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"__[A-Z_]+__", path)
        manage(self.folder, "makemigrations")
        manage(self.folder, "check")
        manage(self.folder, "test", "website")

    def test_the_settings_for_postgresql(self):
        """Needs psycopg, but no server: ``check`` doesn't connect."""
        self.new()
        manage(self.folder, "check", PGDATABASE="site")
        code = "from django.db import connection; print(connection.vendor)"
        found = manage(self.folder, "shell", "-v0", "-c", code, PGDATABASE="site")
        self.assertIn("postgresql", found)

    def test_the_walkthrough(self):
        self.new()
        files = follow_walkthrough(self.folder)
        self.assertEqual(len(files), 11, files)
        manage(self.folder, "makemigrations", "tools", "website")
        manage(self.folder, "migrate")
        manage(self.folder, "seed_tools")
        manage(self.folder, "seed_website")
        manage(self.folder, "test", "website")

    def test_an_app_that_exists(self):
        self.new()
        app = self.folder / "tools"
        (app / "models.py").write_text("# Mine\n")
        other = self.folder.parent / "other"
        self.folder = other
        self.new("Other", "tools", "--copy-app", str(app))
        self.assertEqual((other / "tools/models.py").read_text(), "# Mine\n")

    def test_what_is_refused(self):
        for changes in [
            {"data": "website"},
            {"data": "calendar"},
            {"data": "class"},
            {"data": "My-App"},
            {"name": 'A "quote"'},
            {"name": "<b>"},
        ]:
            with self.subTest(changes=changes):
                self.assert_refused(**changes)
                self.assertFalse(self.folder.exists())
        self.assert_refused("Name", "tools", "--copy-app", "nowhere")

    def test_a_folder_with_something_in_it(self):
        self.folder.mkdir()
        (self.folder / "precious.txt").write_text("Mine")
        self.assert_refused()
        self.assertEqual([p.name for p in self.folder.iterdir()], ["precious.txt"])


if __name__ == "__main__":
    unittest.main()
