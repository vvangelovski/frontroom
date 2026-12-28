"""
PostgreSQL, Redis and a site with several processes, on this computer and only for one experiment.

There's no way to name a server that exists: each of these is made here, in a new folder, listens on
127.0.0.1 only, and is gone afterwards. So nothing here can send traffic to somebody else's site.
"""

import atexit
import contextlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
DATABASE_CACHE = "django.core.cache.backends.db.DatabaseCache"
REDIS_CACHE = "django.core.cache.backends.redis.RedisCache"
# As in the other places that start a site: nothing of the shell's own projects.
SHELL = {
    name: value
    for name, value in os.environ.items()
    if not name.startswith(("PG", "DJANGO", "DATABASE")) and name != "PYTHONPATH"
}
# So that everything is gone after "kill" too, as after Ctrl+C.
for how in (signal.SIGTERM, signal.SIGINT):
    signal.signal(how, signal.default_int_handler)
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def wait_until(what, works, seconds=60):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        with contextlib.suppress(OSError, subprocess.CalledProcessError):
            if works():
                return
        time.sleep(0.1)
    raise RuntimeError(f"{what} didn't start in {seconds} seconds.")


def listens(port):
    with socket.create_connection(("127.0.0.1", port), 1):
        return True


class Postgres:
    """A cluster of its own, with the settings that PostgreSQL comes with."""

    def __init__(self):
        found = shutil.which("initdb") or max(
            Path("/usr/lib/postgresql").glob("*/bin/initdb"), default=None
        )
        if not found:
            raise SystemExit("This needs the programs of PostgreSQL, such as from postgresql-16.")
        self.programs = Path(found).parent
        self.folder = Path(tempfile.mkdtemp(prefix="frontroom-lab-pg-"))
        atexit.register(shutil.rmtree, self.folder, ignore_errors=True)
        self.port = free_port()
        # PostgreSQL refuses to run as root.
        self.as_user = []
        if os.name != "nt" and os.geteuid() == 0:
            shutil.chown(self.folder, "postgres")
            self.as_user = ["runuser", "-u", "postgres", "--"]
        self.run(
            "initdb",
            "-D",
            self.folder / "data",
            "-U",
            "lab",
            "--auth=trust",
            "-E",
            "UTF8",
            "--locale=C.UTF-8",
        )
        self.start()

    def run(self, program, *args):
        command = [*self.as_user, self.programs / program, *args]
        done = subprocess.run(
            [str(part) for part in command],
            cwd=self.folder,
            env=SHELL,
            capture_output=True,
            text=True,
        )
        if done.returncode:
            raise RuntimeError(f"{program}: {done.stderr}")
        return done.stdout.strip()

    def start(self):
        options = f"-p {self.port} -c listen_addresses=127.0.0.1 -k {self.folder}"
        self.run(
            "pg_ctl",
            "-D",
            self.folder / "data",
            "-l",
            self.folder / "log",
            "-o",
            options,
            "-w",
            "start",
        )

    def stop(self, how="fast"):
        self.run("pg_ctl", "-D", self.folder / "data", "-m", how, "-w", "stop")

    def sql(self, text, database="postgres"):
        at = ["-h", "127.0.0.1", "-p", self.port, "-U", "lab", "-d", database]
        return self.run("psql", *at, "-v", "ON_ERROR_STOP=1", "-qAt", "-c", text)

    def close(self):
        with contextlib.suppress(RuntimeError):
            self.stop("immediate")
        shutil.rmtree(self.folder, ignore_errors=True)


class Redis:
    def __init__(self):
        if not shutil.which("redis-server"):
            raise SystemExit("This needs redis-server.")
        self.port = free_port()
        self.start()

    def start(self):
        self.program = subprocess.Popen(
            ["redis-server", "--port", str(self.port), "--bind", "127.0.0.1", "--save", ""],
            cwd=tempfile.gettempdir(),
            stdout=subprocess.DEVNULL,
        )
        wait_until("Redis", lambda: listens(self.port))

    def close(self):
        self.program.kill()
        self.program.wait()


class Site:
    """One of the sites of this repository, or another folder with ``manage.py``."""

    def __init__(self, source, postgres, *, seeds=(), workers=2, threads=4, cache=None, more=None,
                 middleware=(), settings="config.settings"):  # fmt: skip
        self.source, self.postgres = Path(source), postgres
        self.folder = Path(tempfile.mkdtemp(prefix="frontroom-lab-site-"))
        atexit.register(shutil.rmtree, self.folder, ignore_errors=True)
        self.workers, self.threads = workers, threads
        self.port = free_port()
        self.address = f"http://127.0.0.1:{self.port}"
        self.program = None
        self.lab = {
            "settings": settings,
            "folder": str(self.folder),
            "postgres": postgres.port,
            "database": f"lab_{self.port}",
            "cache": REDIS_CACHE if cache else DATABASE_CACHE,
            "cache_location": f"redis://127.0.0.1:{cache.port}" if cache else "django_cache",
            "middleware": list(middleware),
            "more": more or {},
        }
        postgres.sql(f"CREATE DATABASE lab_{self.port}")
        self.manage("migrate", "-v0")
        if not cache:
            self.manage("createcachetable")
        for seed in seeds:
            self.manage(*seed.split())

    def environment(self, debug):
        return {
            **SHELL,
            "LAB": json.dumps({**self.lab, "debug": debug}),
            "DJANGO_SETTINGS_MODULE": "server_settings",
            "PYTHONPATH": os.pathsep.join([str(self.source), str(HERE)]),
            "PYTHONDONTWRITEBYTECODE": "1",
        }

    def manage(self, *command, debug=True):
        done = subprocess.run(
            [sys.executable, "-m", "django", *command],
            cwd=self.source,
            env=self.environment(debug),
            capture_output=True,
            text=True,
        )
        if done.returncode:
            raise RuntimeError(f"{command}: {done.stdout}{done.stderr[-3000:]}")
        return done.stdout.strip()

    def python(self, code):
        return self.manage("shell", "-v0", "-c", code)

    def sql(self, text):
        return self.postgres.sql(text, self.lab["database"])

    def start(self):
        self.log = (self.folder / "log").open("ab")
        self.program = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "gunicorn",
                "django.core.wsgi:get_wsgi_application()",
                "--bind",
                f"127.0.0.1:{self.port}",
                "--workers",
                str(self.workers),
                "--threads",
                str(self.threads),
                "--no-control-socket",
            ],
            cwd=self.folder,
            env=self.environment(False),
            stdout=self.log,
            stderr=self.log,
        )
        wait_until("The site", self.answers)
        return self

    def answers(self):
        with direct.open(self.address + "/", timeout=10) as answer:
            return answer.status == 200

    def processes(self):
        """The workers, without the one that starts them."""
        found = subprocess.run(
            ["pgrep", "-P", str(self.program.pid)], capture_output=True, text=True
        )
        return [int(line) for line in found.stdout.split()]

    def said(self):
        return (self.folder / "log").read_text(errors="replace")

    def stop(self):
        if self.program:
            self.program.terminate()
            try:
                self.program.wait(10)
            except subprocess.TimeoutExpired:
                self.program.kill()
                self.program.wait()
            self.log.close()
            self.program = None

    def close(self):
        self.stop()
        shutil.rmtree(self.folder, ignore_errors=True)
