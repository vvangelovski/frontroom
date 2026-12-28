#!/usr/bin/env python3
"""
Put the files for a server into a site made with Frontroom::

    python add_deploy.py ~/sites/fixers

It adds ``deploy/``, ``config/production.py``, ``config/server.py``, ``config/wsgi.py`` and
``.dockerignore``, and changes nothing that's there. With --replace it takes over newer ones.
"""

import argparse
import shutil
import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def main():
    parser = argparse.ArgumentParser(description="Add the files for a server to a site.")
    parser.add_argument("site", type=Path, help="the folder with manage.py")
    parser.add_argument("--replace", action="store_true", help="also those that differ")
    given = parser.parse_args()
    for needed in ["manage.py", "requirements.txt", "config/settings.py"]:
        if not (given.site / needed).is_file():
            parser.error(f"{given.site} has no {needed}")

    kept = []
    for source in sorted(ASSETS.rglob("*")):
        if not source.is_file() or "__pycache__" in source.parts:
            continue
        name = source.relative_to(ASSETS)
        if name == Path("deploy/dockerignore"):
            name = Path(".dockerignore")
        target = given.site / name
        if target.exists() and target.read_bytes() != source.read_bytes() and not given.replace:
            kept.append(str(name))
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        # Git keeps this, and the server needs it.
        if source.name in {"site", "push.sh", "first-boot.sh"}:
            target.chmod(0o755)
        print(f"wrote {name}")
    if kept:
        print(f"LEFT ALONE, since they differ: {', '.join(kept)}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
