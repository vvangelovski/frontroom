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


if __name__ == "__main__":
    unittest.main()
