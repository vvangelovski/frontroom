import importlib
import re
import unittest
from pathlib import Path

import frontroom

GUIDE = Path(__file__).resolve().parents[1] / "docs/compatibility.md"
PACKAGE = Path(frontroom.__file__).parent


class CompatibilityTests(unittest.TestCase):
    """What docs/compatibility.md names is there."""

    def test_the_names(self):
        text = GUIDE.read_text(encoding="utf-8")
        names = set(re.findall(r"`frontroom\.([\w.]+)`", text))
        self.assertGreater(len(names), 10)
        for name in names:
            module, _, rest = name.partition(".")
            with self.subTest(name=name):
                source = PACKAGE / f"{module}.py"
                if re.fullmatch(r"[EW]\d+", module):  # The id of a check.
                    self.assertIn(f'"{module[1:]}"', (PACKAGE / "checks.py").read_text("utf-8"))
                elif not source.exists():
                    importlib.import_module(f"frontroom.{module}")
                elif rest:
                    self.assertRegex(source.read_text("utf-8"), rf"(?m)^(class|def) {rest}\b")

    def test_the_files_and_blocks(self):
        text = GUIDE.read_text(encoding="utf-8")
        files = set(re.findall(r"`(frontroom/[\w.-]+\.(?:html|css|js))`", text))
        self.assertGreater(len(files), 5)
        for file in files:
            with self.subTest(file=file):
                kind = "templates" if file.endswith(".html") else "static"
                self.assertTrue((PACKAGE / kind / file).is_file())
        named = re.search(r"with the blocks (.*?) \|", text)[1]
        base = (PACKAGE / "templates/frontroom/base.html").read_text(encoding="utf-8")
        blocks = set(re.findall(r"{% block (\w+) %}", base))
        self.assertEqual(set(re.findall(r"`(\w+)`", named)), blocks)

    def test_the_links(self):
        """Every guide's links to files and headings in the repository lead somewhere."""
        pages = [*GUIDE.parent.glob("*.md"), GUIDE.parents[1] / "README.md"]
        for page in pages:
            for link in re.findall(r"\]\((?!https?:)([^)\s]+)\)", page.read_text("utf-8")):
                path, _, heading = link.partition("#")
                target = (page.parent / path).resolve() if path else page
                with self.subTest(page=page.name, link=link):
                    self.assertTrue(target.exists())
                    if heading:
                        self.assertIn(heading, self.headings(target))

    def headings(self, path):
        """As GitHub names them."""
        found = re.findall(r"^#+ (.+)$", path.read_text(encoding="utf-8"), re.M)
        return [re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-") for text in found]


if __name__ == "__main__":
    unittest.main()
