#!/usr/bin/env python3
"""
Opens a running site in Chromium, on a phone and on a desk, and says what's wrong::

    pip install playwright axe-playwright-python && playwright install chromium
    python check_browser.py http://localhost:8000 --log-in editor --admin /data/places/place/

It follows the links of the website and saves pictures in checks/. Look at them: this finds what's
broken, not what's ugly. CHROMIUM can be the path of a browser that's there already.
"""

import argparse
import os
import sys
from pathlib import Path
from urllib.parse import urldefrag, urlsplit

from playwright.sync_api import sync_playwright

try:
    from axe_playwright_python.sync_playwright import Axe
except ImportError:
    Axe = None

SIZES = {"desk": (1360, 850), "phone": (390, 800)}
WIDE = """() => {
  const room = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth <= room) return [];
  return [...document.querySelectorAll("body *")]
    .filter((e) => e.getBoundingClientRect().right > room + 1)
    .slice(0, 3).map((e) => e.tagName.toLowerCase() + "." + e.className);
}"""
BROKEN = """() => [...document.images]
  .filter((i) => i.complete && (!i.naturalWidth || !i.getBoundingClientRect().width) && i.loading !== "lazy")
  .map((i) => i.src)"""  # Lazy ones may not have loaded yet.


def main():
    parser = argparse.ArgumentParser(description="Look at a running site.")
    parser.add_argument("site", help="such as http://localhost:8000")
    parser.add_argument("--log-in", help="an account to look at the admins with")
    parser.add_argument("--password", default="example")
    parser.add_argument("--admin", nargs="*", default=[], help="more pages to look at then")
    parser.add_argument("--limit", type=int, default=12, help="pages of the website")
    parser.add_argument("--allow", nargs="*", default=[], help="other hosts, such as maps")
    parser.add_argument("--pictures", type=Path, default=Path("checks"))
    given = parser.parse_args()
    site = given.site.rstrip("/")
    host = urlsplit(site).netloc
    given.pictures.mkdir(exist_ok=True)
    found = []

    def look(page, address, label):
        where = f"{label} {address}"
        answer = page.goto(site + address)
        page.wait_for_timeout(300)
        if answer.status != 200:
            found.append(f"{where}: status {answer.status}")
        if wide := page.evaluate(WIDE):
            found.append(f"{where}: wider than the screen, because of {wide}")
        broken = [
            address
            for address in page.evaluate(BROKEN)
            if not urlsplit(address).netloc.endswith(tuple(given.allow) or ("\0",))
        ]
        if broken:
            found.append(f"{where}: pictures that don't show: {broken}")
        if Axe and not address.startswith("/cms/"):
            for problem in Axe().run(page).response["violations"]:
                target = problem["nodes"][0]["target"]
                found.append(f"{where}: {problem['id']}, {problem['help']}, at {target}")
        name = address.strip("/").replace("/", "-").replace("?", "-") or "home"
        page.screenshot(path=given.pictures / f"{label}-{name[:60]}.png")

    def watch(context, label):
        page = context.new_page()
        page.on("pageerror", lambda e: found.append(f"{label} {page.url}: {e.message}"))

        def asked(request):
            other = urlsplit(request.url)
            is_other = other.scheme in ("http", "https") and other.netloc != host
            if is_other and not other.netloc.endswith(tuple(given.allow) or ("\0",)):
                found.append(f"{label} {page.url}: asks {other.netloc}")

        page.on("request", asked)
        return page

    with sync_playwright() as play:
        browser = play.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        for label, (width, height) in SIZES.items():
            size = {"viewport": {"width": width, "height": height}}
            page = watch(browser.new_context(**size), label)
            waiting, seen = ["/"], set()
            while waiting and len(seen) < given.limit:
                address = waiting.pop(0)
                if address in seen:
                    continue
                seen.add(address)
                look(page, address, label)
                for link in page.eval_on_selector_all("a[href]", "all => all.map(a => a.href)"):
                    parts = urlsplit(urldefrag(link)[0])
                    # One page of each kind is enough: filters only change the list.
                    is_page = not parts.path.startswith(("/media/", "/static/", "/cms/", "/data/"))
                    if parts.netloc == host and not parts.query and is_page:
                        waiting.append(parts.path)
            if not given.log_in:
                continue
            for scheme in ["light", "dark"]:
                page = watch(browser.new_context(color_scheme=scheme, **size), f"{label}-{scheme}")
                page.goto(f"{site}/cms/login/")
                page.fill("[name=username]", given.log_in)
                page.fill("[name=password]", given.password)
                page.click("button[type=submit]")
                page.wait_for_url(lambda url: "login" not in url)
                for address in ["/data/", *given.admin]:
                    look(page, address, f"{label}-{scheme}")
        browser.close()

    lines = sorted(set(found))
    print("\n".join(lines) or "Nothing found.")
    if not Axe:
        print("Contrast and labels weren't checked: pip install axe-playwright-python")
    print(f"Pictures are in {given.pictures}/. Look at them.")
    sys.exit(bool(lines))


if __name__ == "__main__":
    main()
