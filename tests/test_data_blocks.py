import re
import unittest
from pathlib import Path

from sites import manage

SITE = Path(__file__).resolve().parent / "courses_site"


class DataBlockTests(unittest.TestCase):
    """The tests are in courses_site/website/tests.py. That site uses only what's documented."""

    def test_two_of_the_same_block_on_a_page(self):
        manage(SITE, "makemigrations", "--check", "--dry-run")
        manage(SITE, "check")
        manage(SITE, "test")

    def test_the_code_in_the_guides(self):
        """Each piece under the name of a file is in that file."""
        for name in ["blocks.md", "live.md", "owners.md", "self-service.md"]:
            guide = SITE.parents[1] / "docs" / name
            text = guide.read_text(encoding="utf-8")
            pieces = re.findall(r"^`([\w/.]+)`\n\n```\w+\n(.*?)^```$", text, re.M | re.S)
            self.assertTrue(pieces, guide)
            for name, piece in pieces:
                with self.subTest(guide=guide.name, name=name):
                    self.assertIn(piece, (SITE / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
