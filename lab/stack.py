"""
The server of the skill frontroom-deploy, with its real files, on this computer: releases that fail,
backups that are damaged, and everything gone. For a computer that nothing else depends on::

    python lab/stack.py                  # With Docker.
    SITE_ENGINE=podman python lab/stack.py

It needs Docker or rootless Podman, restic 0.17, the ports 80, 443 and 8000, and a user that isn't root.
For Podman, that user has to be allowed to take port 80: ``net.ipv4.ip_unprivileged_port_start=80``. The
names of the containers are those of a real server, so it stops if there are any already. All of it is
made up and deleted in the end; the backups are a folder. lab/README.md says what that leaves open.
"""

import argparse
import contextlib
import hashlib
import http.client
import http.server
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from datetime import UTC, datetime
from functools import partial
from html.parser import HTMLParser
from pathlib import Path

from servers import ROOT, SHELL, free_port, wait_until
from visitors import Visitor

ENGINE = os.environ.get("SITE_ENGINE", "docker")
SKILL = ROOT / "src/frontroom/.agents/skills/frontroom-deploy"
DOMAIN = "long-pepper.test"
PASSWORD = "only-for-this-hour-4711"
VOLUMES = ["site_media", "site_db", "site_caddy"]
PORTS = [80, 443, 8000]
BROKEN = '\nraise RuntimeError("This release was made not to start.")\n'
# Neither is part of what people entered.
PASSING = {"django_session", "django_cache", "dining_basketline"}


def run(*command, check=True, **options):
    command = [str(part) for part in command]
    options = {"capture_output": True, "text": True, **options}
    done = subprocess.run(command, **options)
    if check and done.returncode:
        raise RuntimeError(f"{' '.join(command)}\n{done.stdout[-2000:]}\n{done.stderr[-3000:]}")
    return done


class Tls(http.client.HTTPSConnection):
    """To this computer, whatever the name. From another of its addresses, to be somebody else."""

    def __init__(self, address):
        context = ssl._create_unverified_context()  # Caddy signed it itself.
        super().__init__(DOMAIN, timeout=60, context=context, source_address=(address, 0))

    def connect(self):
        plain = socket.create_connection(("127.0.0.1", 443), self.timeout, self.source_address)
        self.sock = self._context.wrap_socket(plain, server_hostname=DOMAIN)


class Fields(HTMLParser):
    """What a browser would send if somebody pressed the button of the form that has ``wanted``."""

    def __init__(self, text, wanted):
        super().__init__()
        self.wanted, self.data, self.found, self.area, self.select = wanted, {}, None, None, None
        self.feed(text)
        if self.found is None:
            raise RuntimeError(f"There's no form with {wanted}.")

    def handle_starttag(self, tag, attrs):
        own = dict(attrs)
        name, value = own.get("name"), own.get("value") or ""
        if tag == "form":
            self.data = {}
        elif tag == "input" and name:
            if own.get("type") in ("checkbox", "radio") and "checked" not in own:
                return
            if own.get("type") not in ("submit", "file", "button"):
                self.data.setdefault(name, []).append(value or ("on" if "checked" in own else ""))
        elif tag == "textarea" and name:
            self.area = name
            self.data[name] = [""]
        elif tag == "select" and name:
            self.select = name
        elif tag == "option" and self.select and "selected" in own:
            self.data.setdefault(self.select, []).append(value)

    def handle_data(self, text):
        if self.area:
            self.data[self.area][0] += text

    def handle_endtag(self, tag):
        if tag == "textarea":
            self.area = None
        elif tag == "select":
            self.select = None
        elif tag == "form" and self.found is None and self.wanted in self.data:
            self.found = self.data


class Browser(Visitor):
    """Through Caddy, by https. ``Visitor`` sends a made-up X-Forwarded-For, which Caddy must drop."""

    class There:
        port = 443

    def __init__(self, address="127.0.0.1"):
        super().__init__(self.There)
        self.connection = Tls(address)

    def ask(self, method, path, data=None, headers=None):
        own = {"Host": DOMAIN, "Referer": f"https://{DOMAIN}{path}", **(headers or {})}
        return super().ask(method, path, data, own)

    def log_in(self):
        """One login for both admins."""
        self.get("/cms/login/")
        found = self.post("/cms/login/", {"username": "ada", "password": PASSWORD})
        return [found.status, self.get("/cms/").status, self.get("/data/").status]

    def save(self, path, **changes):
        """Opens a form of an admin, changes something and saves it. The status."""
        data = Fields(self.get(path).text, next(iter(changes))).found
        data.pop("csrfmiddlewaretoken", None)
        return self.post(path, {**data, **changes}).status


class Watch:
    """Asks for the first page twice a second, as a visitor would, and keeps what it saw."""

    def __enter__(self):
        self.seen, self.over = [], threading.Event()
        self.thread = threading.Thread(target=self.look, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.over.set()
        self.thread.join()

    def look(self):
        while not self.over.wait(0.5):
            begun = time.monotonic()
            try:
                status = Browser().get("/").status
            except Exception as error:
                status = type(error).__name__
            self.seen.append([begun, time.monotonic(), status])

    def summary(self):
        bad = [one for one in self.seen if one[2] != 200]
        return {
            "looks": len(self.seen),
            "errors": len(bad),
            "seconds_with_errors": round(bad[-1][1] - bad[0][0], 1) if bad else 0,
            "longest_wait_s": round(max(end - begun for begun, end, _ in self.seen), 1),
            "kinds": sorted({str(status) for *_, status in bad}),
        }


class Server:
    """A folder in the place of /srv/site, and the script ``site`` of the release that's meant."""

    def __init__(self, folder, name):
        self.home = folder / name
        # Its own HOME, so that nobody's ssh key is taken for the backups.
        self.env = {
            **SHELL,
            "SITE_HOME": str(self.home),
            "HOME": str(folder / "home"),
            "SITE_ENGINE": ENGINE,
            "SITE_YES": "1",
            "SITE_BUILD_OPTIONS": "--network host",
        }
        # Podman keeps its images and containers there, and this program has to see the same ones.
        real = Path.home()
        self.env.setdefault("XDG_DATA_HOME", str(real / ".local/share"))
        self.env.setdefault("XDG_CONFIG_HOME", str(real / ".config"))
        (folder / "home/.ssh").mkdir(parents=True, exist_ok=True)

    def site(self, *command, release=None, check=True, **options):
        script = self.home / (f"releases/{release}" if release else "current") / "deploy/site"
        return run("bash", script, *command, check=check, env=self.env, **options)

    def take(self, source, name):
        shutil.copytree(source, self.home / "releases" / name)
        # The script keeps the newest three. What push.sh unpacks has the time of that moment too.
        os.utime(self.home / "releases" / name)

    def init(self, release):
        self.site("init", DOMAIN, "ada@example.org", release=release)
        self.change("secrets/web/site.env", CERTIFICATE="tls internal")

    def change(self, file, **values):
        path = self.home / file
        text = path.read_text()
        for name, value in values.items():
            text = re.sub(rf"^{name}=.*$", lambda _, v=f"{name}={value}": v, text, flags=re.M)
        path.write_text(text)

    def shell(self, code):
        return self.site("manage", "shell", "-v0", "-c", code).stdout.strip()

    def sql(self, text):
        at = [ENGINE, "exec", "site-db", "psql", "-U", "site", "-v", "ON_ERROR_STOP=1", "-qAt"]
        return run(*at, "-c", text).stdout.strip()

    def rows(self):
        names = self.sql(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1"
        ).splitlines()
        text = " UNION ALL ".join(f"SELECT '{n}', count(*) FROM \"{n}\"" for n in names)
        lines = (line.split("|") for line in self.sql(text).splitlines())
        return {name: int(count) for name, count in lines if name not in PASSING}

    def accounts(self):
        found = self.sql("SELECT username, password, is_active FROM auth_user ORDER BY username")
        return hashlib.sha256(found.encode()).hexdigest()

    def files(self):
        text = "cd /srv/media && find . -type f ! -name .keep -exec sha256sum {} + | sort -k2"
        return run(ENGINE, "exec", "site-web", "sh", "-c", text).stdout

    def log(self, name="web", lines=2000):
        done = run(ENGINE, "logs", "--tail", lines, f"site-{name}")
        return done.stdout + done.stderr


class Drills:
    def __init__(self, folder, versions):
        self.folder, self.versions = folder, versions
        self.server = Server(folder, "first")
        self.result, self.bad = {}, []

    def keep(self, name, seen, **held):
        held = {what.replace("_", " "): bool(good) for what, good in held.items()}
        self.result[name] = {**held, "seen": seen}
        print(f"\n{name}")
        for what, good in held.items():
            print(f"  {'yes' if good else 'NO '}  {what}")
            if not good:
                self.bad.append(f"{name}: {what}")
        for what, value in seen.items():
            print(f"       {what}: {json.dumps(value)}", flush=True)

    # What people do on it.

    def order(self):
        """A guest at table 4 sends a coffee to the kitchen. Its row, or None."""
        before = int(self.server.sql("SELECT coalesce(max(id), 0) FROM dining_order"))
        guest = Browser()
        guest.get(self.table)
        guest.post(f"{self.table}basket/", {"change": f"{self.coffee}:1"})
        guest.get(f"{self.table}order/")
        guest.post(f"{self.table}order/", {})
        after = int(self.server.sql("SELECT coalesce(max(id), 0) FROM dining_order"))
        # So that the table never has too many waiting.
        self.server.sql("UPDATE dining_order SET status = 'done'")
        return after if after > before else None

    def add_dish(self, name):
        """With the code that is running now. What it said if it couldn't."""
        done = self.server.site(
            "manage",
            "shell",
            "-v0",
            "-c",
            "from dining.models import Dish, Section\n"
            f"Dish.objects.create(section=Section.objects.first(), name='{name}', price=3)",
            check=False,
        )
        return "" if done.returncode == 0 else done.stderr.strip().splitlines()[0:][-2][:200]

    def both_admins(self):
        """Logs in to both, and changes a dish in one and a picture's title in the other."""
        ada = Browser()
        if ada.log_in() != [302, 200, 200]:
            return False
        mark = f"Changed at {time.time():.0f}"
        dish = self.server.sql("SELECT min(id) FROM dining_dish")
        picture = self.server.sql("SELECT min(id) FROM wagtailimages_image")
        saved = [
            ada.save(f"/data/dining/dish/{dish}/change/", about=mark),
            ada.save(f"/cms/images/{picture}/", title=mark),
        ]
        stored = [
            self.server.sql(f"SELECT about FROM dining_dish WHERE id = {dish}"),
            self.server.sql(f"SELECT title FROM wagtailimages_image WHERE id = {picture}"),
        ]
        return saved == [302, 302] and stored == [mark, mark]

    def release(self, name):
        """The code it ended with, the seconds, and what visitors saw."""
        self.server.take(self.versions[name], name)
        begun = time.monotonic()
        with Watch() as watch:
            done = self.server.site("release", name, release=name, check=False)
        return done, round(time.monotonic() - begun, 1), watch.summary()

    def running(self):
        return (self.server.home / "running").read_text().strip()

    # The drills, in the order in which they need each other.

    def first_release(self):
        server = self.server
        server.take(self.versions["one"], "one")
        server.init("one")
        begun = time.monotonic()
        server.site("release", "one", release="one")
        took = round(time.monotonic() - begun, 1)
        server.site("seed", "seed_dining", "seed_website")
        server.shell(
            "from django.contrib.auth.models import User\n"
            "from django.core.files.base import ContentFile\n"
            "from wagtail.documents.models import Document\n"
            "from wagtail.images.models import Image\n"
            "from wagtail.images.tests.utils import get_test_image_file\n"
            f"User.objects.create_superuser('ada', 'ada@example.org', '{PASSWORD}')\n"
            "for n in range(3):\n"
            "    picture = Image.objects.create(title=f'P{n}', file=get_test_image_file(f'p{n}.png'))\n"
            "    picture.get_rendition('width-100')\n"
            "import secrets\n"
            "for n in range(3):\n"
            "    file = ContentFile(secrets.token_bytes(700_000), f'd{n}.bin')\n"
            "    Document.objects.create(title=f'D{n}', file=file)"
        )
        self.table, self.coffee = server.shell(
            "from dining.models import MenuItem, Table\n"
            "table = Table.objects.get(branch__slug='old-mill', name='4')\n"
            "print(table.get_absolute_url())\n"
            "print(MenuItem.objects.get(branch=table.branch, dish__name='Coffee').pk)"
        ).splitlines()
        self.keep(
            "The first release",
            {"seconds": took, "status": server.site("status").stdout.splitlines()},
            the_page_answers=Browser().get("/").status == 200,
            an_order_goes_through=self.order(),
            both_admins_save=self.both_admins(),
        )

    def proxy(self):
        """Whoever sends too much can't get around the limit with a header."""
        guest, other, pickup = Browser(), Browser("127.0.0.2"), "/at/old-mill/"
        said = []
        for one, times in [(guest, 32), (other, 1)]:
            one.get(pickup)
            one.post(f"{pickup}basket/", {"change": f"{self.coffee}:1"})
            one.get(f"{pickup}order/")
            for n in range(times):
                one.address = f"203.0.113.{n}"  # Made up, another one each time.
                answer = one.post(f"{pickup}order/", {"name": "", "phone": ""})
                said.append("a lot at once" in answer.text)
        direct = run(
            "curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "http://127.0.0.1:8000/readyz"
        )
        self.keep(
            "The limit behind Caddy",
            {"refused_from_number": said.index(True) + 1 if any(said) else None},
            thirty_go_through_and_then_none=said[:32] == [False] * 30 + [True] * 2,
            somebody_at_another_address_is_not_refused=said[32:] == [False],
            the_site_is_ready=direct.stdout == "200",
        )

    def failed_release(self):
        """It changes the database and doesn't start. Its new column has only a default in the code."""
        server = self.server
        done, seconds, seen = self.release("two-breaks")
        dump = re.search(r"\S+\.dump", done.stdout + done.stderr)[0]
        reads = [Browser().get(path).status for path in ("/", self.table)]
        order = self.order()
        refused = self.add_dish("After going back")
        rows = server.rows()
        begun = time.monotonic()
        server.site("restore-dump", dump)
        took = round(time.monotonic() - begun, 1)
        lost = rows["dining_order"] - server.rows()["dining_order"]
        self.keep(
            "A release that doesn't start, with a column that the old one can't live with",
            {
                "seconds": seconds,
                "visitors": seen,
                "the_old_release_adds_a_dish": refused,
                "restore_dump_s": took,
                "orders_lost_by_restoring": lost,
            },
            the_old_one_runs_again=done.returncode != 0 and self.running() == "one",
            pages_and_orders_work=reads == [200, 200] and order,
            but_a_new_dish_is_refused="origin" in refused,
            after_restore_dump_it_can_be_added=not self.add_dish("After restoring"),
            what_came_in_since_is_gone=lost == 1,
            both_admins_save=self.both_admins(),
        )

    def compatible_releases(self):
        """The same column with db_default, then in use, then no longer used, then dropped."""
        steps, good = {}, True
        done, *first = self.release("two-breaks-kindly")
        came_back = done.returncode != 0 and self.running() == "one"
        refused = self.add_dish("With the old code and the new column")
        kindly = came_back and not refused and bool(self.order())
        before, count = "one", self.server.rows()["dining_order"]
        for name in ["two", "three", "four"]:
            _, seconds, seen = self.release(name)
            wrote = [self.add_dish(f"In {name}"), bool(self.order())]
            # And back by hand, as if it had turned out wrong. The one before has to work too.
            back = self.server.site("release", before, release=before, check=False)
            went = [back.returncode, self.running()]
            wrote += [self.add_dish(f"Back in {before}"), bool(self.order()), self.both_admins()]
            forward = self.server.site("release", name, release=name, check=False)
            went += [forward.returncode, self.running()]
            steps[name] = {"seconds": seconds, "visitors": seen, "wrote": wrote, "went": went}
            good = good and wrote == ["", True, "", True, True]
            good = good and went == [0, before, 0, name]
            count, before = count + 2, name
        self.keep(
            "The same change in steps",
            {"failed_first": [*first, refused or "wrote"], "steps": steps},
            after_the_one_that_does_not_start_everything_can_be_written=kindly,
            each_step_and_the_one_before_it_read_and_write=good,
            no_order_is_lost=self.server.rows()["dining_order"] == count,
        )

    def parts_stop(self):
        server, seen = self.server, {}

        def ready():
            done = run(
                "curl", "-s", "-m", "10", "-w", " %{http_code}", "http://127.0.0.1:8000/readyz",
                check=False,
            )  # fmt: skip
            return done.stdout

        for name, how in [("web", "TERM"), ("db", "INT")]:
            began = time.monotonic()
            # As if it had crashed. "stop" would mean that a person wants it so.
            run(ENGINE, "exec", f"site-{name}", "sh", "-c", f"kill -{how} 1", check=False)
            time.sleep(1)
            wait_until(name, lambda: ready() == "ok 200", 90)
            seen[f"{name}_back_after_s"] = round(time.monotonic() - began, 1)
        run(ENGINE, "stop", "site-db")
        gone, page = ready(), Browser().get("/")
        said = [line[:200] for line in server.log().splitlines() if "frontroom.health" in line]
        status = server.site("status").stdout
        run(ENGINE, "start", "site-db")
        wait_until("The site", lambda: ready() == "ok 200", 60)
        seen.update({"readyz": gone, "page": page.status, "log": said[-2:]})
        seen["status_says"] = [line for line in status.splitlines() if "Site:" in line]
        self.keep(
            "Containers that stop",
            seen,
            each_comes_back_by_itself=True,  # Or it would have stopped above.
            readyz_says_503_without_a_database=gone.endswith(" 503"),
            the_log_and_site_status_say_it=said and "DOESN'T ANSWER" in status,
            an_order_goes_through_afterwards=self.order(),
        )

    def backup(self):
        server = self.server
        self.repository = self.folder / "backups"
        server.change("secrets/backup.env", RESTIC_REPOSITORY=self.repository)
        begun = time.monotonic()
        server.site("backup")
        took = round(time.monotonic() - begun, 1)
        self.backed_up = time.time()
        self.then = (server.rows(), server.accounts(), server.files())
        checked = server.site("check-backup").stdout.strip().splitlines()[-1]
        self.keep(
            "The backup",
            {"seconds": took, "check": checked, "bytes": size_of(self.repository)},
            it_can_be_restored="can be restored" in checked,
        )

    def damaged_backups(self):
        """Always a copy. The only good one isn't touched."""
        server, before = self.server, tree(self.repository)
        password = re.search(
            r"RESTIC_PASSWORD=(.+)", (server.home / "secrets/backup.env").read_text()
        )[1]
        env = {**server.env, "RESTIC_PASSWORD": password}
        seen, held = {}, {}
        orders = server.rows()["dining_order"]
        for path in ["/site.dump", "/media.tar"]:
            copy = self.folder / f"copy{path.replace('/', '-')}"
            shutil.copytree(self.repository, copy)
            damage(copy, path, env)
            server.change("secrets/backup.env", RESTIC_REPOSITORY=copy)
            checked = server.site("check-backup", check=False)
            restored = server.site("restore", check=False)
            seen[path] = {
                "check_backup": last_words(checked),
                "restore": last_words(restored),
                "page_afterwards": Browser().get("/").status,
                "orders": [orders, server.rows()["dining_order"]],
            }
            held[f"check-backup refuses a damaged {path}"] = checked.returncode != 0
            held[f"restore says so for {path}, and the site runs"] = (
                restored.returncode != 0 and seen[path]["page_afterwards"] == 200
            )
        held["nothing was replaced by a damaged database"] = seen["/site.dump"]["orders"] == [
            orders,
            orders,
        ]
        server.change("secrets/backup.env", RESTIC_REPOSITORY=self.repository)

        cut = self.folder / "cut.dump"
        whole = sorted((server.home / "dumps").glob("*.dump"))[-1].read_bytes()
        cut.write_bytes(whole[: len(whole) // 2])
        now = server.rows()
        done = server.site("restore-dump", cut, check=False)
        seen["half a dump"] = last_words(done)
        held["half a dump changes nothing"] = done.returncode != 0 and server.rows() == now
        held["the good backup is as it was"] = tree(self.repository) == before
        self.keep("Damaged backups", seen, **held)

    def everything_gone(self):
        """Only the backup and its password are left. Back on a server with nothing on it."""
        old = self.server
        password = re.search(
            r"RESTIC_PASSWORD=(.+)", (old.home / "secrets/backup.env").read_text()
        )[1]
        for _ in range(2):
            self.order()
        late = old.rows()["dining_order"] - self.then[0]["dining_order"]
        clear()
        lost = time.time()
        begun = time.monotonic()
        self.server = new = Server(self.folder, "second")
        new.take(self.versions["four"], "four")
        new.init("four")
        new.change(
            "secrets/backup.env", RESTIC_REPOSITORY=self.repository, RESTIC_PASSWORD=password
        )
        new.site("release", "four", release="four")
        empty = round(time.monotonic() - begun, 1)
        restored = new.site("restore")
        took = round(time.monotonic() - begun, 1)
        rows, accounts, files = new.rows(), new.accounts(), new.files()
        env = {**new.env, "RESTIC_PASSWORD": password, "RESTIC_REPOSITORY": str(self.repository)}
        where = str(old.home / "secrets/web")
        settings = run(
            "restic", "dump", "latest", f"{where}/site.env", "--path", where, env=env
        ).stdout
        self.keep(
            "Everything gone, back from the backup alone",
            {
                "empty_site_after_s": empty,
                "restored_after_s": took,
                "age_of_the_backup_s": round(lost - self.backed_up),
                "orders_lost": late,
                "files": len(files.splitlines()),
                "different_rows": {
                    n: [c, rows.get(n)] for n, c in self.then[0].items() if rows.get(n) != c
                },
                "said": last_words(restored),
            },
            records_are_those_of_the_backup=rows == self.then[0],
            accounts_and_passwords_are_the_same=accounts == self.then[1],
            every_upload_has_its_checksum=files == self.then[2] and files,
            what_came_after_the_backup_is_gone=late >= 2,
            the_old_settings_are_in_it="SECRET_KEY=" in settings,
            both_admins_save=self.both_admins(),
            a_new_order_goes_through=self.order(),
            a_new_backup_works="Done" in new.site("backup").stdout,
        )


def last_words(done):
    lines = (done.stdout + done.stderr).strip().splitlines()
    return [line[:300] for line in lines[-4:]]


def size_of(folder):
    return sum(path.stat().st_size for path in folder.rglob("*") if path.is_file())


def tree(folder):
    """Names and checksums, without the locks that come and go."""
    return {
        str(path.relative_to(folder)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in folder.rglob("*")
        if path.is_file() and "locks" not in path.parts
    }


def damage(repository, path, env):
    """Changes one byte in the middle of a part that this file needs."""
    at = ["restic", "-r", repository, "--no-cache"]
    snapshot = json.loads(run(*at, "snapshots", "latest", "--path", path, "--json", env=env).stdout)
    nodes = json.loads(run(*at, "cat", "tree", f"{snapshot[0]['id']}:/", env=env).stdout)["nodes"]
    wanted = set(nodes[0]["content"])
    for index in run(*at, "list", "index", env=env).stdout.split():
        for pack in json.loads(run(*at, "cat", "index", index, env=env).stdout)["packs"]:
            for blob in pack["blobs"]:
                if blob["type"] == "data" and blob["id"] in wanted:
                    file = repository / "data" / pack["id"][:2] / pack["id"]
                    file.chmod(0o600)
                    data = bytearray(file.read_bytes())
                    data[blob["offset"] + blob["length"] // 2] ^= 0xFF
                    file.write_bytes(data)
                    return
    raise RuntimeError(f"Found nothing of {path} to damage.")


def clear():
    """Only what this program has made. ``main`` stopped if there was anything before."""
    for name in ["web", "caddy", "db"]:
        run(ENGINE, "rm", "-f", f"site-{name}", check=False)
    for name in VOLUMES:
        run(ENGINE, "volume", "rm", name, check=False)
    run(ENGINE, "network", "rm", "site_inside", check=False)


def anything_there():
    names = run(ENGINE, "ps", "-a", "--format", "{{.Names}}").stdout.split()
    found = [name for name in names if name.startswith("site-")]
    found += [n for n in run(ENGINE, "volume", "ls", "-q").stdout.split() if n in VOLUMES]
    for port in PORTS:
        with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), 1):
            found.append(f"port {port}")
    return found


def make_versions(folder, address):
    """The restaurant with the files for a server, and what each release changes in it."""
    base = folder / "one"
    leave = shutil.ignore_patterns("__pycache__", "*.sqlite3", "media")
    shutil.copytree(ROOT / "examples/restaurant", base, ignore=leave)
    wheel = next((folder / "wheel").glob("*.whl")).name
    (base / "requirements.txt").write_text(
        f"Django>=5.2,<6.2\nwagtail==8.1.1\nsegno\nfrontroom @ {address}/{wheel}\n"
    )
    run(sys.executable, SKILL / "scripts/add_deploy.py", base)
    last = max(path.stem for path in (base / "dining/migrations").glob("0*.py"))
    number = int(last[:4])
    found = {"one": base}

    def version(name, source, *, field=None, migration=None, breaks=False):
        target = folder / name
        shutil.copytree(found[source], target)
        models = target / "dining/models.py"
        text = models.read_text()
        text = re.sub(r"    origin = .*\n", "", text)
        if field:
            text, times = re.subn(
                r'(\n    is_listed = models.BooleanField\("on the menu")',
                rf"\n    origin = models.CharField({field})\1",
                text,
            )
            assert times == 1
        models.write_text(text)
        if migration:
            nonlocal number, last
            path = f"{number + 1:04}_{migration[0]}"
            (target / f"dining/migrations/{path}.py").write_text(
                "from django.db import migrations, models\n\n\n"
                "class Migration(migrations.Migration):\n"
                f'    dependencies = [("dining", "{last}")]\n'
                f"    operations = [{migration[1]}]\n"
            )
            if not breaks:
                number, last = number + 1, path
        if breaks:
            with (target / "config/wsgi.py").open("a") as file:
                file.write(BROKEN)
        found[name] = target

    plain = 'max_length=60, blank=True, default=""'
    kind = plain + ', db_default=""'
    add = 'migrations.AddField("dish", "origin", models.CharField({}))'
    remove = 'migrations.RemoveField("dish", "origin")'
    version("two-breaks", "one", field=plain, migration=("origin", add.format(plain)), breaks=True)
    kindly = ("dish_origin", add.format(kind))
    version("two-breaks-kindly", "one", field=kind, migration=kindly, breaks=True)
    version("two", "one", field=kind, migration=kindly)
    # The code forgets it, and the column stays, so that "two" could still run.
    forget = f"migrations.SeparateDatabaseAndState(state_operations=[{remove}])"
    version("three", "two", migration=("forget_origin", forget))
    drop = 'migrations.RunSQL("ALTER TABLE dining_dish DROP COLUMN origin", migrations.RunSQL.noop)'
    version("four", "three", migration=("drop_origin", drop))
    return found


def serve(folder):
    """The wheel of this checkout, for the build of the image. On 127.0.0.1 only."""

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

    port = free_port()
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", port), partial(Quiet, directory=str(folder))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{port}"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("::")[0])
    parser.add_argument("--out", type=Path, default=Path("lab-results"))
    parser.add_argument("--stop-after", metavar="DRILL", help="such as failed_release")
    given = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("The script of the server refuses root, so take a user who may use Docker.")
    for needed in [ENGINE, "restic", "curl", "ssh-keygen", "flock"]:
        if not shutil.which(needed):
            parser.error(f"This needs {needed}.")
    if found := anything_there():
        parser.error(f"Something is there already, and it could be real: {', '.join(found)}")

    folder = Path(tempfile.mkdtemp(prefix="frontroom-lab-stack-"))
    begun, drills = time.monotonic(), None
    try:
        run(sys.executable, "-m", "build", "--wheel", "--outdir", folder / "wheel", ROOT)
        drills = Drills(folder, make_versions(folder, serve(folder / "wheel")))
        for name in ["first_release", "proxy", "failed_release", "compatible_releases",
                     "parts_stop", "backup", "damaged_backups", "everything_gone"]:  # fmt: skip
            getattr(drills, name)()
            if name == given.stop_after:
                break
    finally:
        clear()
        if drills:
            drills.result["about"] = {
                "when": datetime.now(UTC).isoformat(timespec="seconds"),
                "revision": run("git", "-C", ROOT, "rev-parse", "HEAD", check=False).stdout.strip(),
                "engine": run(ENGINE, "--version").stdout.strip(),
                "restic": run("restic", "version").stdout.strip(),
                "seconds": round(time.monotonic() - begun),
            }
            given.out.mkdir(parents=True, exist_ok=True)
            file = given.out / f"{datetime.now(UTC):%Y-%m-%d-%H%M%S}-stack-{ENGINE}.json"
            file.write_text(json.dumps(drills.result, indent=1) + "\n")
            print(f"\nAll of it is in {file}.")
        shutil.rmtree(folder, ignore_errors=True)
    if drills.bad:
        sys.exit("Something didn't hold: " + "; ".join(drills.bad))


if __name__ == "__main__":
    main()
