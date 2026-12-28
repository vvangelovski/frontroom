"""
docs/tutorial.md, done as it's written, and its copy in the skill for coding agents.

The copy is for people and agents who have only the package. After changing the tutorial, write it again:
``python tests/tutorial.py``.
"""

import re
import shlex
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TUTORIAL = ROOT / "docs/tutorial.md"
COPY = ROOT / "src/frontroom/.agents/skills/frontroom/references/walkthrough.md"
REPOSITORY = "https://github.com/vvangelovski/frontroom/blob/main"
PICTURES = "https://raw.githubusercontent.com/vvangelovski/frontroom/main"
NOTE = "<!-- A copy of docs/tutorial.md, written by tests/tutorial.py. Change that one. -->\n"

# A fence, with the name of the file if there's one above it.
FENCE = re.compile(r"(?:^`([\w/.]+)`\n\n)?^```(\w+)\n(.*?)^```$", re.M | re.S)
# These are for a computer without Frontroom, and have no place in a test.
SETTING_UP = {
    "mkdir tool-library",
    "cd tool-library",
    "python3 -m venv .venv",
    ". .venv/bin/activate",
    "python -m pip install frontroom",
    "cd library",
}
SERVER = "python manage.py runserver"


def follow(folder, new, manage):
    """
    Everything on the page from top to bottom. ``new`` gets the arguments of "frontroom new", ``manage`` those of
    manage.py and returns what it said. Returns the names of the files.
    """
    names, said = [], ""
    for name, kind, text in FENCE.findall(TUTORIAL.read_text(encoding="utf-8")):
        if name:
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            names.append(name)
        elif kind == "diff":
            subprocess.run(["git", "apply", "-"], cwd=folder, input=text, text=True, check=True)
        elif kind == "sh":
            for line in text.splitlines():
                if line.startswith("frontroom new "):
                    new(*shlex.split(line)[2:])
                elif line.startswith("python manage.py ") and line != SERVER:
                    said = manage(*shlex.split(line)[2:])
                elif line != SERVER and line not in SETTING_UP:
                    raise AssertionError(f"Nobody tries this line: {line}")
        elif kind == "text":
            if text.strip() not in said:
                raise AssertionError(f"It should say {text!r} and says {said!r}")
        else:
            raise AssertionError(f"What's this? {kind}: {text}")
    return names


def make_copy():
    """The same page, with links that lead somewhere from an installed package too."""
    text = TUTORIAL.read_text(encoding="utf-8")
    text = re.sub(r"!\[([^\]]*)\]\((?!https?:)", rf"![\1]({PICTURES}/docs/", text)
    text = re.sub(r"(?<!!)\]\((?!https?:|#)(?=[\w.])", f"]({REPOSITORY}/docs/", text)
    return NOTE + text


if __name__ == "__main__":
    COPY.write_text(make_copy(), encoding="utf-8")
    print(f"Wrote {COPY.relative_to(ROOT)}.")
