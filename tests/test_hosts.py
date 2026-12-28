"""
Six kinds of Wagtail site, and one that's two of them. Each goes through docs/existing-site.md on one database: before, with
a block, with Backroom, and without both again. tests/hosts/README.md says what's looked at where, and how to run one.

    python tests/test_hosts.py                  # All, as many at once as there are processors.
    python tests/test_hosts.py members sites    # Only these.
"""

import os
import re
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "hosts"))

from lifecycle import UPDATE, Host

# The folders of each host in tests/hosts, and the classes in ``checks`` that are only for it.
HOSTS = {
    "plain": {},
    "layouts": {
        "block": ["layouts.TwoBlocks"],
        # A layout has streams of its own, and the guide's migration needs the path to each.
        "paths": ['""', '"columns.left"', '"columns.right"'],
    },
    "languages": {"block": ["languages.German"]},
    "members": {},
    "desk": {"staff": ["desk.WithBackroom"]},
    "sites": {"block": ["sites.TwoSites"]},
    "both": {"layers": ["languages", "sites", "both"], "block": ["both.GermanSouth"]},
}


class GoingThrough(unittest.TestCase):
    """Also for ``starter.py``."""

    maxDiff = 4000

    def make(self, *layers, **options):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / "site"
        return Host(folder, *layers, **options)

    def go_through(self, host):
        own = f"{host.name}.Always"
        block, staff = (HOSTS.get(host.name, {}).get(part, []) for part in ["block", "staff"])
        host.start()
        before = host.test("baseline", own, snapshot="before")

        host.add_block()
        self.assert_same(host.test("baseline", own, snapshot="block"), before)
        host.write()
        written = host.test("baseline", own, "block", *block, snapshot="written")
        self.assertEqual(written["addresses"], before["addresses"])
        self.assertEqual(written["people"], before["people"])

        host.add_backroom()
        self.assert_same(
            host.test("baseline", own, "block", *block, "staff", *staff, snapshot="staff"),
            written,
        )
        host.look_over()

        found = host.find_blocks()
        for text in [
            r" now: \w+Block .*Tea & talks",
            r" version \d+: .*Not published yet",
            r"Last month",
        ]:
            self.assertRegex(found, text)
        host.convert()
        self.assertEqual(host.find_blocks(), "")
        host.take_out_block()
        host.test("baseline", own, "removed.Content")
        host.take_out_backroom()
        for path, text in host.read().items():
            self.assertNotRegex(text, b"frontroom|backroom", path)
        after = host.test("baseline", own, "removed", snapshot="after")
        host.look_over()
        self.compare_after(before, written, after)

    def assert_same(self, found, wanted):
        for name in wanted:
            self.assertEqual(found[name], wanted[name], name)

    def compare_after(self, before, written, after):
        """What differs from the start is what people did in between, and nothing else."""
        for name in ["addresses", "people"]:
            self.assertEqual(after[name], before[name], name)
        self.assertEqual(after["counts"], written["counts"])
        # No version is gone, and in each only the blocks changed.
        self.assertEqual(list(after["revisions"]), list(written["revisions"]))
        for key, (page, title, body) in written["revisions"].items():
            self.assertEqual(after["revisions"][key], [page, title, converted(body)])
        for key, page in written["pages"].items():
            wanted = {
                **page,
                "published": converted(page["published"]),
                "draft": converted(page["draft"]),
            }
            self.assertEqual(after["pages"][key], wanted)
        self.assertEqual(
            {key: page["frame"] for key, page in after["pages"].items()},
            {key: page["frame"] for key, page in before["pages"].items()},
        )


class HostTests(GoingThrough):
    def test_in_and_out_again(self):
        wanted = [name for name in sys.argv[1:] if name in HOSTS] or list(HOSTS)
        hosts = {
            name: self.make(
                *HOSTS[name].get("layers", [name]), paths=HOSTS[name].get("paths", ['""'])
            )
            for name in wanted
        }
        # Nearly all of it is waiting for a process.
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            done = {name: pool.submit(self.go_through, host) for name, host in hosts.items()}
        for name, one in done.items():
            with self.subTest(host=name):
                one.result()
                print(f"{name}: {hosts[name].count} checks", flush=True)

    def test_the_block_that_stays(self):
        guide = (Path(__file__).resolve().parents[1] / "docs/existing-site.md").read_text("utf-8")
        [piece] = re.findall(r"^class OldTalksBlock.*?(?=^```$)", guide, re.M | re.S)
        folder = Path(__file__).resolve().parent / "hosts/plain/keep"
        self.assertIn(piece, (folder / "home/models.py").read_text("utf-8"))

    def test_plain_without_the_conversion(self):
        """What the guide warns of, and its other way: a block of the host's own with the same name and fields."""
        host = self.make("plain")
        host.start()
        before = host.test("baseline", "plain.Always", snapshot="before")
        host.add_block()
        host.write()
        host.add_backroom()
        written = host.test("block", "staff", snapshot="written")
        host.take_out_block()
        host.take_out_backroom()
        after = host.test("baseline", "unconverted.Hidden", snapshot="after")
        # It's all in the database, as long as nobody saves.
        self.assertEqual(after["revisions"], written["revisions"])
        self.assert_same(
            {name: after[name] for name in ["addresses", "people"]},
            {name: before[name] for name in ["addresses", "people"]},
        )
        host.add("keep")
        host.steps(*UPDATE)
        kept = host.test("baseline", "removed.Uninstalled", "unconverted.Kept", snapshot="kept")
        self.assertEqual(kept["revisions"], written["revisions"])

    @unittest.skipUnless("PGDATABASE" in os.environ, "tox -e postgres has it")
    def test_the_last_seat(self):
        host = self.make("layouts")
        host.add_block()
        host.add_backroom()
        said = host.manage("test", "checks.race")
        self.assertRegex(said, r"Ran 1 test.*\s+OK\s")


def converted(body):
    """What the guide's migration makes of it, at any depth. Said here in another way than there."""
    if isinstance(body, list):
        return [converted(one) for one in body]
    if not isinstance(body, dict):
        return body
    if body.get("type") == "talks":
        heading = body["value"]["heading"].replace("&", "&amp;")
        text = f'<h2>{heading}</h2><p><a href="/talks/">Book a talk</a></p>'
        return {**body, "type": "text", "value": text}
    return {name: converted(value) for name, value in body.items()}


if __name__ == "__main__":
    unittest.main(argv=[one for one in sys.argv if one not in HOSTS])
