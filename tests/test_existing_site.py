"""docs/existing-site.md, done as it's written: put in, looked at, and taken out again."""

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from sites import manage

HERE = Path(__file__).resolve().parent
GUIDE = (HERE.parent / "docs/existing-site.md").read_text(encoding="utf-8")
DIFFS = re.findall(r"^```diff\n(.*?)^```$", GUIDE, re.M | re.S)
FILES = dict(re.findall(r"^`([\w/.]+)`\n\n```python\n(.*?)^```$", GUIDE, re.M | re.S))

FILL = """
from django.contrib.auth.models import User
from school.tests import make_site
from talks.models import Talk
make_site(("text", "<p>Doors open at seven.</p>"))
Talk.objects.create(title="Bees", seats=1, is_public=True)
"""
WRITE = """
from home.models import HomePage
home, about = HomePage.objects.order_by("path")
home.body = [*[(b.block_type, b.value) for b in home.body], ("talks", {"heading": "Tea & talks"})]
home.save_revision().publish()
# Only in a draft.
about.body = [("talks", {"heading": "Not published yet"})]
about.save_revision()
"""
LOOK = """
from home.models import HomePage
for page in HomePage.objects.order_by("path"):
    print(page.slug, "now", page.body.raw_data[:])
    print(page.slug, "draft", page.get_latest_revision_as_object().body.raw_data[:])
"""


class ExistingSiteTests(unittest.TestCase):
    def setUp(self):
        self.site = Path(self.enterContext(tempfile.TemporaryDirectory())) / "site"
        shutil.copytree(
            HERE / "existing_site",
            self.site,
            ignore=shutil.ignore_patterns("__pycache__", "*.sqlite3"),
        )

    def patch(self, *diffs, back=False):
        for diff in diffs:
            command = ["git", "apply", *(["--reverse"] if back else []), "-"]
            subprocess.run(command, cwd=self.site, input=diff, text=True, check=True)

    def shell(self, code):
        return manage(self.site, "shell", "-v0", "-c", code)

    def test_in_and_out_again(self):
        self.assertEqual(len(DIFFS), 7)
        settings, urls, *block = DIFFS
        manage(self.site, "test")
        manage(self.site, "migrate")
        self.shell(FILL)

        # In.
        self.patch(*DIFFS)
        manage(self.site, "makemigrations", "home", "--name", "talks_block")
        manage(self.site, "migrate")
        manage(self.site, "check")
        manage(self.site, "makemigrations", "--check", "--dry-run")
        manage(self.site, "test", "school.tests", "school.after_tests")
        self.shell(WRITE)

        # The line in urls.py can wait for another day.
        self.patch(urls, back=True)
        manage(self.site, "test", "school.tests", "school.after_tests.BlockTests")

        # Out: first the content, then the code.
        found = self.shell(FILES["find_blocks.py"])
        self.assertRegex(found, r"/home/ now: TalksBlock .*Tea & talks")
        self.assertRegex(found, r"/home/about/ version \d+: TalksBlock .*Not published yet")
        name = "home/migrations/0003_talks_to_text.py"
        (self.site / name).write_text(FILES[name], encoding="utf-8")
        manage(self.site, "migrate")
        self.assertEqual(self.shell(FILES["find_blocks.py"]), "")

        self.patch(*reversed(block), back=True)
        manage(self.site, "makemigrations", "home", "--name", "without_talks_block")
        manage(self.site, "migrate")
        manage(self.site, "migrate", "backroom", "zero")
        self.patch(settings, back=True)
        for path in self.site.rglob("*.py"):
            if path.name != "after_tests.py":
                self.assertNotRegex(path.read_text(encoding="utf-8"), "frontroom|backroom", path)
        manage(self.site, "check")
        manage(self.site, "makemigrations", "--check", "--dry-run")
        manage(self.site, "test")
        left = self.shell(LOOK)
        self.assertIn("Doors open at seven.", left)
        self.assertRegex(left, r"home now .*<h2>Tea &amp; talks</h2>")
        self.assertRegex(left, r"about draft .*<h2>Not published yet</h2>")
        self.assertRegex(left, r"about now .*Since 1974")


if __name__ == "__main__":
    unittest.main()
