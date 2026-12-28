"""
The tests of the sites on PostgreSQL::

    tox -e postgres                  # All sites. It needs the programs of PostgreSQL, not a server.
    tox -e postgres -- event salon   # Only these.

It makes a server of its own in a temporary folder, on this computer only, and deletes it afterwards. There's
no way to name another one, and ``PG*`` in your shell doesn't count. The tests in a browser aren't here.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lab"))

from servers import SHELL, Postgres  # noqa: E402

SITES = {
    "courses_site": ("tests/courses_site", ["website.tests", "courses", "studios"]),
    "directory": ("examples/directory", ["website.tests"]),
    "event": ("examples/event", ["website"]),
    "rentals": ("examples/rentals", ["website"]),
    "restaurant": ("examples/restaurant", ["website.tests"]),
    "salon": ("examples/salon", ["website", "salon"]),
    "shop": ("examples/shop", ["website", "shop"]),
    "hosts": ("tests", None),
}


def main():
    names = sys.argv[1:] or list(SITES)
    if unknown := set(names) - set(SITES):
        sys.exit(f"There's no {', '.join(sorted(unknown))}. There are: {', '.join(SITES)}")
    postgres, failed, total = Postgres(), [], 0
    try:
        print(f"Made for this run: PostgreSQL {postgres.sql('SHOW server_version')}", flush=True)
        for name in names:
            folder, tests = SITES[name]
            if tests is None:  # Makes its own sites, with a database each.
                print(f"\n{name}", flush=True)
                own = {**SHELL, "PGHOST": "127.0.0.1", "PGPORT": str(postgres.port)}
                own |= {"PGUSER": "lab", "PGDATABASE": "postgres"}
                command = [sys.executable, "test_hosts.py"]
                if subprocess.run(command, cwd=ROOT / folder, env=own).returncode:
                    failed.append(name)
                continue
            with tempfile.TemporaryDirectory() as place:
                report = Path(place) / "report.json"
                own = {
                    **SHELL,
                    "PGHOST": "127.0.0.1",
                    "PGPORT": str(postgres.port),
                    "PGUSER": "lab",
                    # Django makes "test_…" beside it, and asks "postgres" for that.
                    "PGDATABASE": name,
                    "PYTHONPATH": str(ROOT / "tests"),
                    "TEST_REPORT": str(report),
                }
                print(f"\n{name}", flush=True)
                runner = ["--testrunner", "postgres_runner.PostgresRunner"]
                command = [sys.executable, "-Wignore", "manage.py", "test", *runner, *tests]
                done = subprocess.run(command, cwd=ROOT / folder, env=own)
                seen = json.loads(report.read_text()) if report.exists() else None
                if done.returncode or not seen or not seen["tests"]:
                    failed.append(name)
                if seen:
                    total += seen["tests"]
                    print(f"{name}: {seen['tests']} tests on {seen['database']}", flush=True)
                    for test, reason in seen["skipped"]:
                        print(f"  skipped: {test}: {reason}", flush=True)
    finally:
        postgres.close()
    print(
        f"\n{total} tests on PostgreSQL, beside those of the hosts. {'Failed: ' + ', '.join(failed) if failed else 'OK'}"
    )
    sys.exit(bool(failed))


if __name__ == "__main__":
    # So that a mistake here can't lead to a server of somebody's.
    for name in [name for name in os.environ if name.startswith("PG")]:
        del os.environ[name]
    main()
