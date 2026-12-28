"""
The tests in a browser. Elsewhere they're skipped without one, so this fails if they are.

With E2E_BROWSER=firefox or webkit it's the short round: those with the tag "browsers". With a folder in
E2E_TRACES, each test that fails leaves a recording there.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from frontroom.browsers import launch_browser

ROOT = Path(__file__).resolve().parents[1]
if folder := os.environ.get("E2E_TRACES"):
    os.environ["E2E_TRACES"] = str(Path(folder).resolve())  # The tests run in other folders.
is_short = os.environ.get("E2E_BROWSER", "chromium") not in ("", "chromium")

with sync_playwright() as play:
    browser = launch_browser(play)
    print(f"{browser.browser_type.name} {browser.version}", flush=True)
    browser.close()

for site in ["tests/courses_site", "examples/restaurant", "examples/directory", "examples/salon"]:
    command = [sys.executable, "manage.py", "test", "website.test_browser"]
    if is_short:
        command += ["--tag", "browsers"]
    subprocess.run(command, cwd=ROOT / site, check=True)

# A site that had markup and styles of its own before Frontroom came.
sys.path.insert(0, str(ROOT / "tests/hosts"))
from lifecycle import Host  # noqa: E402

with tempfile.TemporaryDirectory() as place:
    host = Host(place, "layouts")
    host.add_block()
    host.add_backroom()
    command = [sys.executable, "manage.py", "test", "checks.in_browser"]
    if is_short:
        command += ["--tag", "browsers"]
    subprocess.run(command, cwd=place, env=host.environment, check=True)

if not is_short:
    command = [sys.executable, "-m", "unittest", "test_demo.BrowserTests"]
    subprocess.run(command, cwd=ROOT / "tests", check=True)
