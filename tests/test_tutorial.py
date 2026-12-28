import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from sites import manage
from tutorial import COPY, follow, make_copy

from frontroom.cli import main


class TutorialTests(unittest.TestCase):
    def test_from_beginning_to_end(self):
        """Each file, change and command of docs/tutorial.md, in its order. The last command is the site's own tests."""
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / "library"

        def new(name, *more):
            self.assertEqual(name, folder.name)
            with contextlib.redirect_stdout(io.StringIO()):
                main(["new", str(folder), *more])

        names = follow(folder, new, lambda *command: manage(folder, *command))
        self.assertEqual(len(names), 11, names)
        self.assertEqual(len(set(names)), 11, "a file is there twice")
        manage(folder, "makemigrations", "--check", "--dry-run")

    def test_the_copy_in_the_skill(self):
        self.assertEqual(
            COPY.read_text(encoding="utf-8"), make_copy(), "Run python tests/tutorial.py"
        )


if __name__ == "__main__":
    unittest.main()
