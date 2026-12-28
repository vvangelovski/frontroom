import unittest
from pathlib import Path

from sites import manage

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class ExampleTests(unittest.TestCase):
    """Each has tests of its own, in website/tests.py."""

    def check(self, name, *apps):
        folder = EXAMPLES / name
        manage(folder, "check")
        manage(folder, "test", "website", *apps)

    def test_directory(self):
        self.check("directory")

    def test_event(self):
        self.check("event")

    def test_rentals(self):
        self.check("rentals")

    def test_restaurant(self):
        self.check("restaurant")

    def test_salon(self):
        self.check("salon", "salon")

    def test_shop(self):
        self.check("shop", "shop")


if __name__ == "__main__":
    unittest.main()
