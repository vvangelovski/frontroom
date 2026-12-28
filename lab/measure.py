"""
Five situations with many people at once, on servers that are made for it and gone afterwards::

    python lab/measure.py                          # All of them, the small profile.
    python lab/measure.py orders ticket            # Only these.
    python lab/measure.py live --browser           # The same pages in real browsers too.
    python lab/measure.py --profile capacity       # The large one. Takes minutes, and all processors.

It writes what it measured to a file in ``--out``, one number for each request, and prints a summary. It
ends with an error if something was sold twice or got lost. How long things took is never an error: that
depends on the computer. lab/README.md says how to read it.
"""

import argparse
import json
import os
import platform
import random
import re
import statistics
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from servers import ROOT, Postgres, Redis, Site
from visitors import Visitor, together

SEED = 20261228
MIDDLEWARE = ["lab_middleware.visitor_address", "lab_middleware.count_queries"]
SIZES = {
    "smoke": {"orders": [5], "live": [10], "ticket": [2], "search": [1_000], "salon": [100]},
    "capacity": {
        "orders": [25, 100],
        "live": [100, 500],
        "ticket": [10, 50],
        "search": [10_000, 100_000],
        "salon": [1_000, 10_000],
    },
}
# After any of these, the larger sizes of a situation are left out.
MOST_ERRORS = 0.05
MOST_SECONDS_AT_95 = 10
LEAST_MEMORY_MB = 1_000
MOST_SECONDS = 600


class Stop(Exception):
    pass


def percentile(values, part):
    values = sorted(values)
    return values[min(len(values) - 1, round(part * (len(values) - 1)))]


class Meter:
    """The time, bytes and queries of each request, and what the servers used meanwhile."""

    def __init__(self, site):
        self.site, self.lock = site, threading.Lock()
        self.samples, self.errors = [], []

    def __enter__(self):
        self.begun, self.used = time.monotonic(), self.processor_seconds()
        self.peak, self.over = 0, threading.Event()
        self.watch = threading.Thread(target=self.watch_memory, daemon=True)
        self.watch.start()
        return self

    def __exit__(self, *_):
        self.seconds = time.monotonic() - self.begun
        self.used = self.processor_seconds() - self.used
        self.over.set()
        self.watch.join()

    def watch_memory(self):
        while not self.over.wait(0.25):
            self.peak = max(self.peak, sum(memory(p) for p in self.site.processes()))

    def processor_seconds(self):
        return sum(processor(p) for p in self.site.processes())

    def note(self, kind, work, *args, expected=(200, 302), **kwargs):
        """Does it, and keeps the numbers. ``None`` if there was no answer."""
        try:
            answer = work(*args, **kwargs)
        except Exception as error:
            with self.lock:
                self.errors.append([kind, repr(error)])
            return None
        with self.lock:
            self.samples.append(
                [
                    kind,
                    round(answer.seconds * 1000, 1),
                    answer.status,
                    answer.size,
                    int(answer.headers.get("X-Queries", 0)),
                ]
            )
            if answer.status not in expected:
                self.errors.append([kind, answer.status])
        return answer

    def summary(self):
        found = {}
        for kind in dict.fromkeys(sample[0] for sample in self.samples):
            own = [sample for sample in self.samples if sample[0] == kind]
            times = [sample[1] for sample in own]
            found[kind] = {
                "requests": len(own),
                "p50_ms": percentile(times, 0.5),
                "p95_ms": percentile(times, 0.95),
                "queries": round(statistics.median(sample[4] for sample in own)),
                "bytes": round(statistics.median(sample[3] for sample in own)),
            }
        return {
            "seconds": round(self.seconds, 1),
            "requests_a_second": round(len(self.samples) / self.seconds, 1),
            "errors": len(self.errors),
            "site_processor_seconds": round(self.used, 2),
            "site_peak_memory_mb": round(self.peak),
            "requests": found,
        }


def processor(pid):
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()
    except OSError:
        return 0
    return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


def memory(pid):
    try:
        found = re.search(r"VmRSS:\s+(\d+)", Path(f"/proc/{pid}/status").read_text())
    except OSError:
        return 0
    return int(found[1]) / 1024 if found else 0


def left_mb():
    return int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[1]) / 1024


# Five situations. Each gives a Meter, and {what has to hold: whether it did}.


def orders(site, count, given):
    """A whole restaurant sends its order, and everybody presses the button twice."""
    if not getattr(site, "is_open", False):
        site.python(
            "from dining.models import Table; from dining import service\n"
            "from django.contrib.auth.models import User\n"
            "boss = User.objects.get(username='admin')\n"
            "for table in Table.objects.filter(branch__is_listed=True):\n"
            "    if not service.open_sitting(table): service.open_table(table, boss)"
        )
        site.is_open = True
    tables = site.python(
        "from dining.models import Table, MenuItem\n"
        "for t in Table.objects.filter(branch__is_listed=True, sittings__closed=None).order_by('-pk'):\n"
        "    dish = MenuItem.objects.get(branch=t.branch, dish__name='Coffee')\n"
        "    print(t.get_absolute_url(), dish.pk)"
    ).splitlines()
    before = int(site.sql("SELECT count(*) FROM dining_order"))
    meter = Meter(site)
    # Not more than six at a table: the ninth order that waits there is refused, on purpose.
    if count > 6 * len(tables):
        raise Stop(f"There are only {len(tables)} tables.")
    guests = [(Visitor(site), *tables[n % len(tables)].split()) for n in range(count)]

    def choose(who):
        guest, table, dish = who
        meter.note("menu", guest.get, table)
        meter.note("add a dish", guest.post, f"{table}basket/", {"change": f"{dish}:1"})
        meter.note("check", guest.get, f"{table}order/")

    def send(who):
        guest, table = who
        return meter.note("send", guest.post, f"{table}order/", {})

    with meter:
        together(choose, guests)
        both = [(one, table) for guest, table, _ in guests for one in (guest, guest.again())]
        together(send, both)
    made = int(site.sql("SELECT count(*) FROM dining_order")) - before
    owners = int(
        site.sql(
            f"SELECT count(DISTINCT owner) FROM (SELECT owner FROM dining_order ORDER BY id DESC LIMIT {made}) o"
        )
    )
    return meter, {
        "one order for each guest who pressed twice": made == owners == count,
        "seen": {"guests": count, "presses": count * 2, "orders": made},
    }


def live(site, count, given):
    """Pages that stay open. One change is made, and each page has to have it in time."""
    is_restaurant = "restaurant" in str(site.source)
    every = 4 if is_restaurant else 15
    if is_restaurant:
        address = site.python(
            "from dining.models import Table\n"
            "print(Table.objects.get(branch__slug='old-mill', name='4').get_absolute_url())"
        )
        change = "UPDATE dining_dish SET about = 'Changed {}' WHERE name = 'Coffee'"
    else:
        address = "/"
        change = "UPDATE event_session SET notice = 'Changed {}' WHERE slug = 'words-before-boxes'"
    mark = f"Changed {count}"
    rounds = 3 if is_restaurant else 2
    meter, chance = Meter(site), random.Random(SEED)
    pages = [(Visitor(site), chance.random() * every) for _ in range(count)]
    changed, seen = [], []

    def stay(page):
        visitor, wait = page
        time.sleep(wait)
        answer = meter.note("whole page", visitor.get, address)
        stamp = re.search(r'data-live-stamp="(\w+)"', answer.text) if answer else None
        stamp, has_it = stamp and stamp[1], False
        until = time.monotonic() + rounds * every
        while time.monotonic() < until:
            time.sleep(every)
            if is_restaurant:
                look = meter.note("look for changes", visitor.get, address, X_Live="1")
                if not look or look.text == stamp:
                    continue
                stamp = look.text
            answer = meter.note("whole page", visitor.get, address)
            if answer and mark in answer.text and not has_it:
                has_it = True
                seen.append(time.monotonic() - changed[0])

    def make_change():
        time.sleep(every * 1.5)
        # The moment before: a page that has it can't be earlier.
        changed.append(time.monotonic())
        site.sql(change.format(count))

    with meter:
        editor = threading.Thread(target=make_change)
        editor.start()
        together(stay, pages)
        editor.join()
    late = [round(seconds, 2) for seconds in seen if seconds > every + 2]
    return meter, {
        "every page has the change": len(seen) == count,
        "seen": {
            "pages": count,
            "interval_s": every,
            "requests_in_an_interval": round(len(meter.samples) / meter.seconds * every, 1),
            "megabytes_in_an_interval": round(
                sum(sample[3] for sample in meter.samples) / meter.seconds * every / 1e6, 2
            ),
            "seconds_until_seen_p50": round(percentile(seen, 0.5), 1) if seen else None,
            "seconds_until_seen_max": round(max(seen), 1) if seen else None,
            "later_than_interval_and_2_s": len(late),
        },
    }


def ticket(site, count, given):
    """One ticket is left, and all of them press at the same moment. Ten times."""
    meter, sold, block = Meter(site), [], None
    with meter:
        for _ in range(10):
            kind = site.sql(
                "INSERT INTO event_ticketkind (name, about, price, places, is_on_sale) "
                "VALUES ('Last ' || clock_timestamp()::text, '', 10, 1, true) RETURNING id"
            )
            people = [Visitor(site) for _ in range(count)]
            for person in people:
                page = meter.note("page", person.get, "/tickets/")
                block = re.search(r'name="block" value="([\w.-]+)"', page.text)[1]
            form = {"block": block, "kind": kind, "name": "Mira", "email": "mira@example.com"}

            def send(person, form=form):
                return meter.note("reserve", person.post, "/tickets/", form, expected=(302, 422))

            answers = together(send, people)
            stored = int(site.sql(f"SELECT count(*) FROM event_ticket WHERE kind_id = {kind}"))
            receipt = re.compile(r"/tickets/[0-9a-f-]{36}/")
            told = sum(bool(receipt.search(a.headers.get("Location", ""))) for a in answers if a)
            sold.append([stored, told])
            # Out of the way, so that the page stays as it is.
            site.sql(f"UPDATE event_ticketkind SET is_on_sale = false WHERE id = {kind}")
    return meter, {
        "one ticket sold each time, to one who was told so": sold == [[1, 1]] * 10,
        "seen": {"people": count, "rounds": 10, "sold_and_told": sold},
    }


def search(site, count, given):
    """A directory with many entries, and people who look for a few of them, or for all."""
    site.python(
        "import random\n"
        "from places.models import Kind, Place\n"
        f"random.seed({SEED})\n"
        f"have, want = Place.objects.count(), {count}\n"
        "words = 'amber birch cedar dune ember fjord grove heath iris jade'.split()\n"
        "Place.objects.bulk_create([Place(name=f'{random.choice(words)} {n}', slug=f'made-{n}',\n"
        "    summary='Mends things', street=f'Lane {n}', area=random.choice(words), status='published',\n"
        "    latitude=random.uniform(41.9, 42.1), longitude=random.uniform(21.3, 21.5))\n"
        "    for n in range(have, want)], batch_size=5000)\n"
        "kinds = list(Kind.objects.all())\n"
        "through = Place.kinds.through\n"
        "new = Place.objects.filter(kinds=None).values_list('pk', flat=True)\n"
        "through.objects.bulk_create([through(place_id=pk, kind_id=random.choice(kinds).pk)\n"
        "    for pk in new], batch_size=5000)"
    )
    site.sql("ANALYZE")
    chance, meter = random.Random(SEED), Meter(site)
    visitor = Visitor(site)
    visitor.get("/?q=nothing-has-this")  # Warm.

    def stored(what, words):
        """What the page should find, asked of the database without the site."""
        have = " AND ".join(
            f"(concat_ws('|', p.name, p.summary, p.street, p.area) ILIKE '%{word}%' OR EXISTS ("
            "SELECT 1 FROM places_place_kinds t JOIN places_kind k ON k.id = t.kind_id "
            f"WHERE t.place_id = p.id AND k.name ILIKE '%{word}%'))"
            for word in words
        )
        return site.sql(
            f"SELECT {what} FROM places_place p WHERE status = 'published' AND {have or 'true'}"
        )

    def entries(text):
        """The links in the list, not those in the data for the map."""
        return re.findall(r'<h3><a href="/places/([\w-]+)/"', text)

    seen, is_right, is_small = {}, [], []
    with meter:
        for kind, asked, times in [
            ("one entry", lambda: f"?q={chance.randrange(count // 2, count)}", 30),
            ("a word that many have", lambda: "?q=amber", 8),
            ("everything", lambda: "", 8),
            ("everything, last page", lambda: "?page=999999", 8),
        ]:
            until = time.monotonic() + 40
            for _ in range(times):
                query = asked()
                answer = meter.note(kind, visitor.get, f"/{query}")
                if answer:
                    words = [query.removeprefix("?q=")] if "q=" in query else []
                    total = int(stored("count(*)", words))
                    said = re.search(r'role="status">\s*(\d+) place', answer.text)
                    rows, markers = len(entries(answer.text)), answer.text.count('"lat": ')
                    is_right.append(bool(said) and int(said[1]) == total)
                    wanted = min(total, 25)
                    if "last" in kind:
                        wanted = (total - 1) % 25 + 1
                    is_small.append(max(rows, markers) <= wanted == rows and answer.size < 100_000)
                    seen[kind] = {"found": total, "entries": rows, "markers": markers}
                if time.monotonic() > until:
                    break
        # From page to page, by the links. All of the word would be 760 pages in the largest size.
        words = ["amber"] if count <= 1_000 else ["amber", "77"]
        address, walked, pages = f"/?q={'+'.join(words)}", [], 0
        while address and pages < 200:
            answer = meter.note("from page to page", visitor.get, address)
            pages += 1
            walked += entries(answer.text) if answer else []
            following = answer and re.search(r'rel="next" href="([^"#]+)', answer.text)
            address = following and "/" + following[1].replace("&amp;", "&")
    expected = stored("string_agg(slug, ' ' ORDER BY name, id)", words).split()
    requests = meter.summary()["requests"]
    return meter, {
        "each page says how many the database has": all(is_right),
        "never more than 25 entries, 25 markers and 100 KB": all(is_small),
        "from page to page, each entry comes once and in order": walked == expected,
        # One more is to count them.
        "no query for each row": requests["everything"]["queries"]
        <= requests["one entry"]["queries"] + 1,
        "seen": {
            "rows": count,
            "pages": seen,
            "walked": {"pages": pages, "entries": len(walked), "expected": len(expected)},
        },
    }


def salon(site, count, given):
    """A full book, and people who want the same stylist for times that overlap."""
    site.python(
        "from datetime import timedelta\n"
        "from django.utils import timezone\n"
        "from salon.models import Booking, Quarter, Service, Stylist\n"
        "stylists, service = list(Stylist.objects.all()), Service.objects.first()\n"
        "start = timezone.now().replace(hour=8, minute=0, second=0, microsecond=0)\n"
        f"have = Booking.objects.filter(name='Before').count()\n"
        "new = []\n"
        f"for n in range(have, {count}):\n"
        "    day, slot = divmod(n // len(stylists), 16)\n"
        "    begins = start - timedelta(days=day + 30) + timedelta(minutes=30 * slot)\n"
        "    new.append(Booking(service=service, stylist=stylists[n % len(stylists)], starts=begins,\n"
        "        ends=begins + timedelta(minutes=30), minutes=30, price=10, name='Before', status='done'))\n"
        "made = Booking.objects.bulk_create(new, batch_size=2000)\n"
        "Quarter.objects.bulk_create([Quarter(stylist_id=b.stylist_id, booking=b,\n"
        "    starts=b.starts + timedelta(minutes=15 * n)) for b in made for n in (0, 1)], batch_size=5000)"
    )
    site.sql("ANALYZE")
    found = site.python(
        "from django.utils import timezone\n"
        "from salon.models import Service\n"
        "from salon.times import able, last_day, offered\n"
        "today = timezone.localdate()\n"
        "for service in Service.objects.public():\n"
        "    if service.minutes < 30: continue\n"
        "    for stylist in able(service):\n"
        "        for day, times in offered(service, [stylist], today, last_day()).items():\n"
        "            times = [timezone.localtime(t).strftime('%Y-%m-%dT%H:%M') for t in times]\n"
        "            if len(times) > 8: print(service.slug, stylist.slug, times[2], times[3], times[4])\n"
        "    break"
    ).splitlines()
    people, taken, meter = 10, [], Meter(site)
    rounds = random.Random(SEED).sample(found, min(8, len(found)))
    with meter:
        for line in rounds:
            service, stylist, *times = line.split()
            crowd = [(Visitor(site), times[n % len(times)]) for n in range(people)]

            def send(who, service=service, stylist=stylist):
                person, at = who
                form = {"name": "Mira", "email": "mira@example.com", "phone": "", "wish": ""}
                address = f"/book/{service}/?stylist={stylist}&time={at}"
                return meter.note("book", person.post, address, form, expected=(302, 422))

            for person, at in crowd:
                meter.note(
                    "choose a time", person.get, f"/book/{service}/?stylist={stylist}&time={at}"
                )
            answers = together(send, crowd)
            taken.append(sum(answer.status == 302 for answer in answers if answer))
    overlaps = int(
        site.sql(
            "SELECT count(*) FROM salon_booking a JOIN salon_booking b ON a.id < b.id "
            "AND a.stylist_id = b.stylist_id AND a.starts < b.ends AND b.starts < a.ends "
            "WHERE a.status IN ('booked','arrived','done') AND b.status IN ('booked','arrived','done')"
        )
    )
    return meter, {
        "nobody is booked twice": overlaps == 0 and min(taken) >= 1,
        "seen": {
            "bookings_before": count,
            "people": people,
            "got_one": taken,
            "overlaps": overlaps,
        },
    }


SITUATIONS = {
    "orders": (orders, "restaurant", ["seed_dining --restaurants 5", "seed_website"]),
    "live": (live, "event", ["seed_event", "seed_website"]),
    "live-restaurant": (live, "restaurant", ["seed_dining", "seed_website"]),
    "ticket": (ticket, "event", ["seed_event", "seed_website"]),
    "search": (search, "directory", ["seed_places", "seed_website"]),
    "salon": (salon, "salon", ["seed_salon", "seed_website"]),
}


def in_browsers(site, given, count=3):
    """The same page in Chromium, where the scripts of the site do the asking."""
    from playwright.sync_api import sync_playwright

    is_restaurant = "restaurant" in str(site.source)
    every = 4 if is_restaurant else 15
    address, change, mark = "/", None, "Changed in browsers"
    if is_restaurant:
        address = site.python(
            "from dining.models import Table\n"
            "print(Table.objects.get(branch__slug='old-mill', name='4').get_absolute_url())"
        )
        change = f"UPDATE dining_dish SET about = '{mark}' WHERE name = 'Coffee'"
    else:
        change = f"UPDATE event_session SET notice = '{mark}' WHERE slug = 'words-before-boxes'"
    asked, seen = [], []
    with sync_playwright() as play:
        browser = play.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        pages = [browser.new_context().new_page() for _ in range(count)]
        for page in pages:
            page.goto(site.address + address)
            # Not the styles and pictures that come with a page.
            page.on(
                "request", lambda r: r.resource_type in ("fetch", "document") and asked.append(1)
            )
        begun = time.monotonic()
        pages[0].wait_for_timeout(every * 1000)
        site.sql(change)
        changed = time.monotonic()
        for page in pages:
            page.get_by_text(mark).first.wait_for(timeout=(every + 5) * 1000)
            seen.append(round(time.monotonic() - changed, 1))
        pages[0].wait_for_timeout(max(0, every * 2.2 - (time.monotonic() - begun)) * 1000)
        seconds = time.monotonic() - begun
        browser.close()
    return {
        "pages": count,
        "interval_s": every,
        "requests_for_each_page_in_an_interval": round(len(asked) / count / seconds * every, 2),
        # One after another, so the later ones can be a little too high.
        "seconds_until_seen": seen,
    }


def about(given, postgres):
    def say(*command):
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        return done.stdout.strip()

    import django

    model = re.search(r"model name\s*:\s*(.+)", Path("/proc/cpuinfo").read_text())
    return {
        "when": datetime.now(UTC).isoformat(timespec="seconds"),
        "revision": say("git", "rev-parse", "HEAD"),
        "changed_files": len(say("git", "status", "--porcelain").splitlines()),
        "seed": SEED,
        "profile": given.profile,
        "processor": f"{os.cpu_count()} x {model[1] if model else platform.machine()}",
        "memory_mb": round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**20),
        "python": platform.python_version(),
        "django": django.__version__,
        "postgresql": postgres.sql("SHOW server_version"),
        "processes": given.workers,
        "threads_each": 4,
        "cache": "Redis" if given.redis else "DatabaseCache",
        "asked_from": "the same computer, so both share its processors",
    }


def main():
    parser = argparse.ArgumentParser(description="Many people at once, on this computer only.")
    parser.add_argument("names", nargs="*", metavar="SITUATION", help=", ".join(SITUATIONS))
    parser.add_argument("--profile", choices=list(SIZES), default="smoke")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--redis", action="store_true", help="instead of DatabaseCache")
    parser.add_argument("--browser", action="store_true", help="live pages also in Chromium")
    parser.add_argument("--out", type=Path, default=Path("lab-results"))
    given = parser.parse_args()
    if not Path("/proc/meminfo").exists():
        parser.error("It reads what the processes use from /proc, so it needs Linux.")
    if unknown := set(given.names) - set(SITUATIONS):
        parser.error(f"There's no {', '.join(sorted(unknown))}. There are: {', '.join(SITUATIONS)}")

    postgres, cache, is_good, begun = Postgres(), None, True, time.monotonic()
    try:
        cache = Redis() if given.redis else None
        result = {"about": about(given, postgres), "situations": []}
        for name in given.names or SITUATIONS:
            work, source, seeds = SITUATIONS[name]
            site = Site(
                ROOT / "examples" / source,
                postgres,
                seeds=seeds,
                workers=given.workers,
                cache=cache,
                middleware=MIDDLEWARE,
            )
            try:
                site.start()
                for count in SIZES[given.profile][name.split("-")[0]]:
                    if time.monotonic() - begun > MOST_SECONDS:
                        raise Stop(f"It's been {MOST_SECONDS} seconds.")
                    if left_mb() < LEAST_MEMORY_MB:
                        raise Stop("There's hardly any memory left.")
                    for _ in range(10):  # So that each process has read its code.
                        Visitor(site).get("/")
                    meter, held = work(site, count, given)
                    one = {
                        "situation": name,
                        "how": "HTTP",
                        "size": count,
                        "seen": held.pop("seen"),
                        "held": held,
                        **meter.summary(),
                        "errors_seen": meter.errors[:20],
                        "raw": {
                            "fields": ["kind", "ms", "status", "bytes", "queries"],
                            "samples": meter.samples,
                        },
                    }
                    result["situations"].append(one)
                    is_good = is_good and all(held.values())
                    tell(one)
                    if len(meter.errors) > MOST_ERRORS * max(len(meter.samples), 1):
                        raise Stop(f"{len(meter.errors)} errors.")
                    slowest = max(part["p95_ms"] for part in one["requests"].values())
                    if slowest > MOST_SECONDS_AT_95 * 1000:
                        raise Stop(f"One in twenty took {slowest / 1000:.0f} seconds or more.")
            except Stop as stop:
                print(f"{name}: stopped here. {stop}", flush=True)
                result["situations"].append({"situation": name, "stopped": str(stop)})
            else:
                if given.browser and name.startswith("live"):
                    seen = in_browsers(site, given)
                    result["situations"].append(
                        {"situation": name, "how": "Chromium", "seen": seen}
                    )
                    print(f"{name}, in Chromium: {json.dumps(seen)}", flush=True)
            finally:
                site.close()
        given.out.mkdir(parents=True, exist_ok=True)
        file = given.out / f"{datetime.now(UTC):%Y-%m-%d-%H%M%S}-{given.profile}-{os.getpid()}.json"
        file.write_text(json.dumps(result, indent=1) + "\n")
        print(f"\nAll of it is in {file}.")
    finally:
        for one in (cache, postgres):
            if one:
                one.close()
    if not is_good:
        sys.exit("Something didn't hold.")


def tell(one):
    holds = ", ".join(f"{name}: {'yes' if good else 'NO'}" for name, good in one["held"].items())
    print(f"\n{one['situation']}, {one['size']}. {holds}")
    print(f"  {json.dumps(one['seen'])}")
    print(
        f"  {one['seconds']} s, {one['errors']} errors, processes of the site: "
        f"{one['site_processor_seconds']} s of processor, {one['site_peak_memory_mb']} MB"
    )
    for kind, part in one["requests"].items():
        print(
            f"  {kind:<24}{part['requests']:>6} requests  p50 {part['p50_ms']:>8} ms  p95 "
            f"{part['p95_ms']:>8} ms  {part['queries']:>4} queries  {part['bytes']:>9} bytes",
            flush=True,
        )


if __name__ == "__main__":
    main()
