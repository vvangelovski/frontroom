import importlib
import re
import unittest
from pathlib import Path

import frontroom
from frontroom.conf import DEFAULTS

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs/compatibility.md"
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

    def test_the_settings(self):
        """Every one, and no other."""
        table = GUIDE.read_text(encoding="utf-8").split("## Settings\n")[1].split("\n## ")[0]
        self.assertEqual(re.findall(r"^\| `([A-Z_]+)` \|", table, re.M), list(DEFAULTS))

    def test_the_example_in_the_readme(self):
        """It's the one from the tutorial, whose code is run."""
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        piece = re.search(r"^`website/blocks.py`\n\n```python\n.*?^```$", text, re.M | re.S)[0]
        self.assertIn(piece, (GUIDE.parent / "tutorial.md").read_text(encoding="utf-8"))

    def test_the_links(self):
        """All links and pictures to files and headings in the repository lead somewhere."""
        pages = [
            *ROOT.glob("*.md"),
            *GUIDE.parent.glob("*.md"),
            *ROOT.glob("examples/*/*.md"),
            ROOT / "tests/hosts/README.md",
            ROOT / "lab/README.md",
            *PACKAGE.glob(".agents/skills/*/*.md"),
            *PACKAGE.glob(".agents/skills/*/references/*.md"),
        ]
        for page in pages:
            for link in re.findall(r"\]\((?!https?:)([^)\s]+)\)", page.read_text("utf-8")):
                path, _, heading = link.partition("#")
                target = (page.parent / path).resolve() if path else page
                with self.subTest(page=page.name, link=link):
                    self.assertTrue(target.exists())
                    if heading:
                        self.assertIn(heading, self.headings(target))

    def test_the_code_with_a_link(self):
        """It's in that file."""
        for name, least in [("extending.md", 6), ("self-service.md", 5)]:
            page = GUIDE.parent / name
            pieces = re.findall(
                r"^From \[.+?\]\((\S+)\):\n\n```\w+\n(.*?)^```$",
                page.read_text("utf-8"),
                re.M | re.S,
            )
            self.assertGreaterEqual(len(pieces), least)
            for path, piece in pieces:
                with self.subTest(page=name, path=path):
                    self.assertIn(piece, (page.parent / path).read_text("utf-8"))

    def test_the_links_of_the_copy(self):
        """The tutorial in the skill has whole addresses, of files that are here."""
        page = PACKAGE / ".agents/skills/frontroom/references/walkthrough.md"
        links = re.findall(
            r"\]\(https://[\w./]+/vvangelovski/frontroom/(?:blob/)?main/([^)#]+)",
            page.read_text(encoding="utf-8"),
        )
        self.assertGreater(len(links), 5)
        for link in links:
            with self.subTest(link=link):
                self.assertTrue((ROOT / link).is_file())

    def headings(self, path):
        """As GitHub names them, and the names from before that still work."""
        text = path.read_text(encoding="utf-8")
        found = re.findall(r"^#+ (.+)$", text, re.M)
        names = [re.sub(r"[^\w\- ]", "", one.lower()).replace(" ", "-") for one in found]
        return names + re.findall(r'<a id="([\w-]+)">', text)


if __name__ == "__main__":
    unittest.main()
