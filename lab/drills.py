"""
What happens to a site when a part of it dies, on servers that are made for it and gone afterwards::

    python lab/drills.py                     # All of them. About two minutes.
    python lab/drills.py worker database     # Only these.
    CHROMIUM=... python lab/drills.py live   # This one needs Playwright and a browser.

Each says what a visitor saw, what the log said, and what has to hold. It ends with an error if something
didn't. What needs containers, a new release or a backup is in stack.py.
"""

import argparse
import contextlib
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

import psycopg
from servers import ROOT, Postgres, Redis, Site, wait_until
from visitors import Visitor

MIDDLEWARE = [
    "frontroom.middleware.health",
    "frontroom.middleware.request_id",
    "lab_middleware.visitor_address",
]
MORE = {
    "LOGGING": {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {"request_id": {"()": "frontroom.middleware.RequestId"}},
        "formatters": {
            "line": {"format": "{levelname} [{request_id}] {name}: {message}", "style": "{"}
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "filters": ["request_id"],
                "formatter": "line",
            }
        },
        "root": {"handlers": ["console"], "level": "WARNING"},
    }
}


def restaurant(postgres, cache=None):
    site = Site(
        ROOT / "examples/restaurant",
        postgres,
        seeds=["seed_dining", "seed_website"],
        cache=cache,
        middleware=MIDDLEWARE,
        more=MORE,
    )
    site.table, site.coffee = site.python(
        "from dining.models import MenuItem, Table\n"
        "table = Table.objects.get(branch__slug='old-mill', name='4')\n"
        "print(table.get_absolute_url())\n"
        "print(MenuItem.objects.get(branch=table.branch, dish__name='Coffee').pk)"
    ).splitlines()
    return site.start()


def guest_with_a_coffee(site):
    guest = Visitor(site)
    guest.get(site.table)
    guest.post(f"{site.table}basket/", {"change": f"{site.coffee}:1"})
    guest.get(f"{site.table}order/")
    return guest


def rows(site):
    return {
        table: int(site.sql(f"SELECT count(*) FROM dining_{table}"))
        for table in ["order", "orderline", "basketline"]
    }


def seconds_until(what, works, seconds=60):
    begun = time.monotonic()
    wait_until(what, works, seconds)
    return round(time.monotonic() - begun, 1)


def look(site, path):
    """The status, or how it failed, and the seconds. On a new connection."""
    begun = time.monotonic()
    try:
        found = Visitor(site).get(path).status
    except Exception as error:
        found = type(error).__name__
    return [found, round(time.monotonic() - begun, 1)]


def said_since(site, before, words=("ERROR", "WARNING", "Worker")):
    """The lines that somebody would look for, without those of a traceback."""
    lines = site.said()[before:].splitlines()
    return [line[:220] for line in lines if any(word in line for word in words)]


def process_of(site, port):
    """The one that has this end of a connection to the database."""
    for line in Path("/proc/net/tcp").read_text().splitlines()[1:]:
        fields = line.split()
        if int(fields[1].partition(":")[2], 16) == port and fields[3] == "01":
            wanted = f"socket:[{fields[9]}]"
            for process in site.processes():
                for link in Path(f"/proc/{process}/fd").iterdir():
                    with contextlib.suppress(OSError):
                        if str(link.readlink()) == wanted:
                            return process
    raise RuntimeError(f"No process of the site has port {port}.")


def worker(postgres):
    """A process of the site is killed in the middle of an order, and a phone goes away after one."""
    site = restaurant(postgres)
    try:
        guest, before, log = guest_with_a_coffee(site), rows(site), len(site.said())
        saw = []

        def send():
            begun = time.monotonic()
            try:
                saw.append(guest.post(f"{site.table}order/", {}).status)
            except Exception as error:
                saw.append(type(error).__name__)
            saw.append(round(time.monotonic() - begun, 1))

        at = f"host=127.0.0.1 port={postgres.port} user=lab dbname={site.lab['database']}"
        with psycopg.connect(at) as other:
            # The order is written before its lines, so it stops between the two.
            other.execute("LOCK TABLE dining_orderline IN EXCLUSIVE MODE")
            sending = threading.Thread(target=send)
            sending.start()
            waits = (
                "SELECT client_port FROM pg_stat_activity WHERE wait_event_type = 'Lock' "
                f"AND datname = '{site.lab['database']}'"
            )
            wait_until("The order", lambda: postgres.sql(waits))
            dead = process_of(site, int(postgres.sql(waits)))
            others = [process for process in site.processes() if process != dead]
            os.kill(dead, signal.SIGKILL)
            back = seconds_until(
                "Another process", lambda: len(set(site.processes()) - {dead}) > len(others)
            )
            sending.join()
            meanwhile = look(site, site.table)
        time.sleep(1)  # The database notices only now that nobody is there.
        after = rows(site)
        guest.get(f"{site.table}order/")
        again = guest.post(f"{site.table}order/", {}).status
        once = rows(site)

        # The other half: it's stored, and the phone never hears of it.
        lost = guest_with_a_coffee(site)
        body = urlencode({"csrfmiddlewaretoken": lost.token})
        cookies = "; ".join(f"{name}={value}" for name, value in lost.cookies.items())
        with socket.create_connection(("127.0.0.1", site.port)) as phone:
            phone.sendall(
                f"POST {site.table}order/ HTTP/1.1\r\nHost: 127.0.0.1\r\nCookie: {cookies}\r\n"
                f"Content-Type: application/x-www-form-urlencoded\r\nContent-Length: {len(body)}"
                f"\r\nConnection: close\r\n\r\n{body}".encode()
            )
        wait_until("The order", lambda: rows(site)["order"] == once["order"] + 1)
        pressed_again = lost.post(f"{site.table}order/", {}).status
        finally_ = rows(site)
        return {
            "nothing of the cut order is stored": after == before,
            "the basket is still there, and the second try stores it once": again == 302
            and once["order"] == before["order"] + 1
            and once["orderline"] == before["orderline"] + 1,
            "a phone that heard nothing and presses again doesn't order twice": finally_["order"]
            == once["order"] + 1,
            "seen": {
                "guest_saw": saw,
                "others_meanwhile": meanwhile,
                "new_process_after_s": back,
                "rows": [before, after, once, finally_],
                "pressed_again": pressed_again,
                "log": said_since(site, log),
            },
        }
    finally:
        site.close()


def dependency(postgres, cache, stop, start, hang=None):
    """Stops something that the site needs, looks, and lets it come back."""
    site = restaurant(postgres, cache)
    try:
        guest = guest_with_a_coffee(site)
        before, log, processes = rows(site), len(site.said()), set(site.processes())
        well = {path: look(site, path) for path in ["/livez", "/readyz", "/"]}
        stop()
        gone = {path: look(site, path) for path in ["/livez", "/readyz", "/", site.table]}
        page = Visitor(site).get("/")
        token = "Traceback" not in page.text and "OperationalError" not in page.text
        try:
            order = guest.post(f"{site.table}order/", {}).status
        except Exception as error:
            order = type(error).__name__
        start()
        back = seconds_until("The site", lambda: look(site, "/readyz")[0] == 200)
        first = look(site, "/")
        # As the guest does it: "Something went wrong", back, and press again.
        guest.get(f"{site.table}order/")
        guest.post(f"{site.table}order/", {})
        after = rows(site)
        seen = {
            "well": well,
            "gone": gone,
            "order_while_gone": order,
            "ready_again_after_s": back,
            "first_page": first,
            "rows": [before, after],
            "log": said_since(site, log),
        }
        held = {
            "/livez says that the process is fine": gone["/livez"][0] == 200,
            "/readyz says that it can't work": gone["/readyz"][0] == 503,
            "visitors aren't shown what's inside": token,
            "it goes on by itself, with the same processes": first[0] == 200
            and set(site.processes()) == processes,
            "the order is stored once": after["order"] == before["order"] + 1,
        }
        if hang:
            hang[0]()
            seen["hanging"] = {path: look(site, path) for path in ["/livez", "/readyz"]}
            hang[1]()
            seen["ready_after_hanging_s"] = seconds_until(
                "The site", lambda: look(site, "/readyz")[0] == 200
            )
            found = seen["hanging"]["/readyz"]
            held["/readyz doesn't wait for one that hangs"] = found[0] == 503 and found[1] < 5
        return {**held, "seen": seen}
    finally:
        site.close()


def database(postgres):
    """PostgreSQL is killed, comes back, and then hangs."""

    def tell_all(what):
        head = int((postgres.folder / "data/postmaster.pid").read_text().split()[0])
        children = subprocess.run(["pgrep", "-P", str(head)], capture_output=True, text=True)
        for process in [head, *map(int, children.stdout.split())]:
            with contextlib.suppress(ProcessLookupError):
                os.kill(process, what)

    return dependency(
        postgres,
        None,
        lambda: postgres.stop("immediate"),
        postgres.start,
        hang=[lambda: tell_all(signal.SIGSTOP), lambda: tell_all(signal.SIGCONT)],
    )


def cache(postgres):
    """The cache goes, in a site that has it in Redis."""
    redis = Redis()
    try:
        return dependency(postgres, redis, redis.close, redis.start)
    finally:
        redis.close()


def live(postgres):
    """Somebody fills in a form beside a live part. The network goes, and then the site."""
    from playwright.sync_api import sync_playwright

    site = Site(
        ROOT / "examples/event",
        postgres,
        seeds=["seed_event", "seed_website"],
        middleware=MIDDLEWARE,
        more=MORE,
    )
    change = "UPDATE event_session SET notice = '{}' WHERE slug = 'words-before-boxes'"
    form = {"name": "Mira Long-Name", "email": "mira@example.com"}
    try:
        site.python(
            "from website.models import ContentPage\n"
            "page = ContentPage.objects.get(slug='tickets')\n"
            "page.body = [('timetable', {'heading': 'Timetable'}), ('tickets', {'heading': 'Kinds'})]\n"
            "page.save_revision().publish()"
        )
        site.start()
        with sync_playwright() as play:
            browser = play.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
            context = browser.new_context()
            page = context.new_page()
            page.goto(site.address + "/tickets/")
            page.select_option("[name=kind]", index=1)
            for name, value in form.items():
                page.fill(f"[name={name}]", value)
            page.evaluate("window.sameDocument = true")

            def kept():
                return page.evaluate("window.sameDocument === true") and all(
                    page.input_value(f"[name={name}]") == value for name, value in form.items()
                )

            def cut(name, off, on):
                off()
                begun = time.monotonic()
                page.get_by_text("may be out of date").first.wait_for(timeout=25_000)
                noticed, still = round(time.monotonic() - begun, 1), kept()
                on()
                site.sql(change.format(name))
                begun = time.monotonic()
                page.get_by_text(name).first.wait_for(timeout=25_000)
                return {
                    "told_after_s": noticed,
                    "up_to_date_after_s": round(time.monotonic() - begun, 1),
                    "form_kept": still and kept(),
                    "note_is_gone": page.locator("text=No answer. This is from").count() == 0,
                }

            seen = {
                "network": cut(
                    "The network is back",
                    lambda: context.set_offline(True),
                    lambda: context.set_offline(False),
                ),
                "site": cut("The site is back", site.stop, site.start),
            }
            page.click("form button:has-text('Reserve')")
            page.wait_for_url(re.compile(r"/tickets/[0-9a-f-]{36}/"))
            browser.close()
        stored = site.sql("SELECT count(*) FROM event_ticket WHERE name = 'Mira Long-Name'")
        return {
            "what was typed stays, in the same page": all(s["form_kept"] for s in seen.values()),
            "the page says that it's old, and later that it isn't": all(
                s["note_is_gone"] for s in seen.values()
            ),
            "the form can still be sent, once": stored == "1",
            "seen": seen,
        }
    finally:
        site.close()


DRILLS = {"worker": worker, "database": database, "cache": cache, "live": live}


def main():
    parser = argparse.ArgumentParser(description="Parts of a site die, on this computer only.")
    parser.add_argument("names", nargs="*", metavar="DRILL", help=", ".join(DRILLS))
    parser.add_argument("--out", type=Path, default=Path("lab-results"))
    given = parser.parse_args()
    if unknown := set(given.names) - set(DRILLS):
        parser.error(f"There's no {', '.join(sorted(unknown))}. There are: {', '.join(DRILLS)}")
    postgres, result, bad = Postgres(), {}, []
    try:
        for name in given.names or DRILLS:
            print(f"\n{name}: {DRILLS[name].__doc__}", flush=True)
            result[name] = held = DRILLS[name](postgres)
            for what, good in held.items():
                if what != "seen":
                    print(f"  {'yes' if good else 'NO '}  {what}")
                    if not good:
                        bad.append(f"{name}: {what}")
            for what, value in held["seen"].items():
                print(f"       {what}: {json.dumps(value)}", flush=True)
    finally:
        postgres.close()
        given.out.mkdir(parents=True, exist_ok=True)
        file = given.out / f"{datetime.now(UTC):%Y-%m-%d-%H%M%S}-drills.json"
        file.write_text(json.dumps(result, indent=1) + "\n")
        print(f"\nAll of it is in {file}.")
    if bad:
        sys.exit("Something didn't hold: " + "; ".join(bad))


if __name__ == "__main__":
    main()
