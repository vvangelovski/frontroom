"""
Takes a small Wagtail site through docs/existing-site.md, and back out, on one database. Each folder here is a
site that differs from ``tests/existing_site`` in one way::

    host/    the site before Frontroom
    block/   what its developers write for the block, where the guide's own lines don't fit
    staff/   the same for the step with Backroom

A file that ends in ``.append`` goes on the end of the one that's there. ``checks/`` has what's looked at.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GUIDE = (ROOT / "docs/existing-site.md").read_text(encoding="utf-8")
FILES = dict(re.findall(r"^`([\w/.]+)`\n\n```python\n(.*?)^```$", GUIDE, re.M | re.S))
DIFFS = {
    re.search(r"^\+\+\+ b/(.+)$", piece, re.M)[1]: piece
    for diff in re.findall(r"^```diff\n(.*?)^```$", GUIDE, re.M | re.S)
    for piece in re.split(r"^(?=--- )", diff, flags=re.M)
    if piece
}
SETTINGS, URLS = "school/settings.py", "school/urls.py"
UPDATE = ["check", "makemigrations", "migrate", "makemigrations --check --dry-run"]
CONVERTED = "home/migrations/0009_talks_to_text.py"


class Host:
    # For each host with a StreamField of its own: where in it a talks block can be.
    paths = ('""',)
    settings = SETTINGS

    def __init__(self, folder, *layers, paths=paths, python=sys.executable, base="existing_site"):
        self.folder, self.name, self.python, self.paths = Path(folder), layers[-1], python, paths
        self.layers, self.count = layers, 0
        if base:
            shutil.copytree(
                HERE.parent / base,
                self.folder,
                ignore=shutil.ignore_patterns(
                    "__pycache__", "*.sqlite3", "tests.py", "after_tests.py"
                ),
                dirs_exist_ok=True,
            )
        self.environment = {
            **{name: value for name, value in os.environ.items() if name != "PYTHONPATH"},
            "PYTHONPATH": str(HERE),
            "PYTHONDONTWRITEBYTECODE": "1",
            "HOST": self.name,
        }
        if "PGDATABASE" in os.environ:
            self.make_database(f"host_{self.name}")
        self.add("host")
        self.before = self.read()

    def make_database(self, name):
        import psycopg

        with psycopg.connect(dbname="postgres", autocommit=True) as server:
            server.execute(f'DROP DATABASE IF EXISTS "{name}"')
            server.execute(f'CREATE DATABASE "{name}"')
        self.environment["PGDATABASE"] = name

    # The code

    def add(self, part):
        for layer in self.layers:
            for source in sorted((HERE / layer / part).rglob("*")):
                if source.is_dir() or "__pycache__" in source.parts:
                    continue
                target = self.folder / source.relative_to(HERE / layer / part)
                target.parent.mkdir(parents=True, exist_ok=True)
                if source.suffix == ".append":
                    with target.with_suffix("").open("a", encoding="utf-8") as file:
                        file.write(source.read_text(encoding="utf-8"))
                else:
                    shutil.copyfile(source, target)

    def patch(self, names, part):
        """The lines of the guide, but for files that this host has its own of."""
        for name in names:
            if not any((HERE / layer / part / name).exists() for layer in self.layers):
                self.apply(DIFFS[name])
        self.add(part)

    def apply(self, diff):
        subprocess.run(["git", "apply", "-"], cwd=self.folder, input=diff, text=True, check=True)

    def read(self):
        """Every file of the site but the migrations, which stay."""
        return {
            path: path.read_bytes()
            for path in self.folder.rglob("*")
            if path.is_file()
            and not {"migrations", "__pycache__"} & set(path.parts)
            and "sqlite3" not in path.name
        }

    def put_back(self, *names):
        """These files as they were, or all."""
        for path in self.read():
            name = str(path.relative_to(self.folder))
            if names and name not in names:
                continue
            if path in self.before:
                path.write_bytes(self.before[path])
            else:
                path.unlink()

    # Commands

    def manage(self, *command, **environment):
        done = subprocess.run(
            [self.python, "manage.py", *command],
            cwd=self.folder,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env={**self.environment, **environment},
        )
        if done.returncode:
            raise AssertionError(f"{self.name}: {' '.join(command)}\n{done.stdout}\n{done.stderr}")
        return done.stdout + done.stderr

    def shell(self, code):
        return self.manage("shell", "-v0", "-c", code)

    def test(self, *names, snapshot=None):
        """On the database as it is. Returns the snapshot."""
        names = [f"checks.{name}" for name in names]
        place = self.folder / f"{snapshot}.json"
        said = self.manage(
            "test",
            "--testrunner",
            "checks.runner.SameDatabase",
            *names,
            **({"SNAPSHOT": str(place)} if snapshot else {}),
        )
        self.count += int(re.search(r"^Ran (\d+) test", said, re.M)[1])
        if "skipped" in said:
            raise AssertionError(said)
        return json.loads(place.read_text(encoding="utf-8")) if snapshot else None

    def steps(self, *commands):
        """Commands of ``manage.py`` one after the other in one process, which is much quicker."""
        self.shell(f"from checks.steps import run; run({', '.join(map(repr, commands))})")

    # The stages

    def start(self):
        self.steps(*UPDATE, "seed")

    def add_block(self):
        self.patch([SETTINGS], "none")
        self.patch([name for name in DIFFS if name not in (SETTINGS, URLS)], "block")
        self.steps(*UPDATE)

    def write(self):
        self.shell("from checks.write import write; write()")

    def add_backroom(self):
        self.patch([URLS], "staff")
        self.steps(*UPDATE)

    def find_blocks(self):
        return self.shell(FILES["find_blocks.py"])

    def convert(self):
        text = FILES["home/migrations/0003_talks_to_text.py"]
        last = max(path.stem for path in (self.folder / "home/migrations").glob("0*.py"))
        text = text.replace("0002_talks_block", last)
        rows = ", ".join(f"(TalksToText(), {path})" for path in self.paths)
        text = text.replace('(TalksToText(), "")', rows)
        (self.folder / CONVERTED).write_text(text, encoding="utf-8")
        self.manage("migrate")

    def take_out_block(self):
        """Step 3 of the guide. Both packages are still there, for blocks of other kinds."""
        changed = [str(path.relative_to(self.folder)) for path in self.read()]
        admin = "talks/admin.py"  # Belongs to the step with Backroom.
        self.put_back(*(name for name in changed if name not in (self.settings, URLS, admin)))
        self.steps(*UPDATE)

    def take_out_backroom(self):
        """Step 4."""
        self.put_back("talks/admin.py")
        self.put_back(URLS)
        self.steps("migrate backroom zero")
        self.put_back()
        self.uninstall()
        self.steps("check", "makemigrations --check --dry-run")

    # For ``starter.py``, which has an environment of its own.

    def uninstall(self):
        pass

    def look_over(self):
        pass
