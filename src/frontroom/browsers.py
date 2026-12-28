"""For our own tests with Playwright, in the examples too. It may change at any time."""

import os
import re
from pathlib import Path

BROWSERS = ["chromium", "firefox", "webkit"]


def launch_browser(play):
    """
    The one that E2E_BROWSER names, or Chromium, for tests with Playwright. CHROMIUM can be the path of a
    Chromium that's there already. The others always use Playwright's own.
    """
    name = os.environ.get("E2E_BROWSER") or "chromium"
    if name not in BROWSERS:
        raise ValueError(f"E2E_BROWSER is {name!r}, and can be {', '.join(BROWSERS)}.")
    path = os.environ.get("CHROMIUM") if name == "chromium" else None
    return getattr(play, name).launch(executable_path=path or None)


def cut_off(page):
    """No answers any more. In Firefox, being offline doesn't count for a site on the same computer."""
    page.route("**/*", _refuse)
    page.context.set_offline(True)


def connect_again(page):
    page.unroute("**/*", _refuse)
    page.context.set_offline(False)


def _refuse(route):
    route.abort("internetdisconnected")


def close_after(test, context):
    """
    Closes ``context`` after ``test``. With a folder in E2E_TRACES, a test that failed leaves a file
    there for "playwright show-trace". What people type is in it, so only use it with made-up data.
    """
    folder = os.environ.get("E2E_TRACES")
    if folder:
        context.tracing.start(screenshots=True, snapshots=True)

    def close():
        found = test._outcome.result
        failed = [one for one, _ in [*found.failures, *found.errors]]
        if folder and test in [getattr(one, "test_case", one) for one in failed]:
            number = len(list(Path(folder).glob("*.zip"))) + 1
            name = re.sub(r"[^\w.-]", "-", test.id())
            context.tracing.stop(
                path=Path(folder) / f"{context.browser.browser_type.name}-{name}-{number}.zip"
            )
        context.close()

    test.addCleanup(close)
