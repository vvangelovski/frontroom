"""The other half of ``frontroom demo``: fills the site and serves it. Started by ``run`` only."""

import json
import os
import sys
import threading
from pathlib import Path


class WrongDatabase(Exception):
    pass


def check_databases(databases, folder):
    """Before anything is written: every one is the SQLite file in the folder of this demo."""
    expected = (Path(folder) / "db.sqlite3").resolve()
    if not databases:
        raise WrongDatabase("There's no database.")
    for alias, database in databases.items():
        if database.get("ENGINE") != "django.db.backends.sqlite3":
            raise WrongDatabase(f"{alias} isn't SQLite but {database.get('ENGINE')}.")
        # As text: SQLite takes "file:…" for an address, and "" or ":memory:" for no file at all.
        name = str(database.get("NAME") or "")
        if not Path(name).is_absolute() or Path(name).resolve() != expected:
            raise WrongDatabase(f"{alias} is at {name!r} and not at {expected}.")


def end_with_the_other():
    """Also if that was killed, so that no server is left behind."""
    # Not by way of sys.stdin: Python can't end by itself while another thread waits in there.
    while os.read(0, 1024):
        pass
    os._exit(0)


def main():
    threading.Thread(target=end_with_the_other, daemon=True).start()
    demo = json.loads(os.environ["FRONTROOM_DEMO"])
    folder = Path(demo["folder"])
    sys.path.insert(0, demo["site"])

    import django
    from django.conf import settings

    check_databases(settings.DATABASES, folder)
    django.setup()

    # An ordinary module of the example, found by way of sys.path.
    import demo as example
    from django.core.management import call_command
    from wagtail.models import Site

    call_command("migrate", verbosity=0, interactive=False)
    for seed in example.SEEDS:
        call_command(seed)
    Site.objects.update(hostname="127.0.0.1", port=demo["port"])

    text, first = example.introduce(f"http://127.0.0.1:{demo['port']}")
    unfinished = folder / "introduction.part"
    unfinished.write_text(json.dumps({"text": text, "open": first}), encoding="utf-8")
    unfinished.rename(folder / "introduction.json")
    # Without the reloader, which would run all of this a second time.
    call_command("runserver", f"127.0.0.1:{demo['port']}", use_reloader=False)


if __name__ == "__main__":
    main()
