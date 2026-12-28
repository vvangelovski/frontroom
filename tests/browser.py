"""The tests in a browser. Elsewhere they're skipped without one, so this fails if they are."""

import subprocess
import sys
from pathlib import Path

import playwright  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]

for site in ["tests/courses_site", "examples/restaurant"]:
    command = [sys.executable, "manage.py", "test", "website.test_browser"]
    subprocess.run(command, cwd=ROOT / site, check=True)

command = [sys.executable, "-m", "unittest", "test_demo.BrowserTests"]
subprocess.run(command, cwd=ROOT / "tests", check=True)
