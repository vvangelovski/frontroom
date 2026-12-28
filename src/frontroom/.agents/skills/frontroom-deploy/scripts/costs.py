#!/usr/bin/env python3
"""
What a server at Hetzner costs a month right now, and which sizes can be had::

    python costs.py [--location nbg1]

It only reads. It needs Hetzner's program ``hcloud``, logged in ("hcloud context create NAME").
Without that, take the table in references/costs.md and say how old it is.
"""

import argparse
import json
import subprocess
import sys

IPV4 = 0.50  # A month, without VAT. The program can't look it up: checked on 2026-12-27.


def ask(what):
    try:
        done = subprocess.run(  # noqa: S603
            ["hcloud", what, "list", "-o", "json"],  # noqa: S607
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        sys.exit("There's no hcloud here. Use references/costs.md and say how old it is.")
    if done.returncode:
        sys.exit(done.stderr.strip())
    return json.loads(done.stdout) or []


def price(item, location, kind="price_monthly"):
    for one in item["prices"]:
        if one["location"] == location:
            return float(one[kind]["net"])
    return None


def main():
    parser = argparse.ArgumentParser(description="Monthly prices of servers at Hetzner.")
    parser.add_argument("--location", action="append", help="such as nbg1, fsn1 or hel1")
    given = parser.parse_args()
    places = given.location or ["nbg1", "fsn1", "hel1"]

    boxes = []
    for box in ask("storage-box-type"):
        for one in box["prices"]:
            cost = (float(one["price_monthly"]["net"]), float(one["setup_fee"]["net"]))
            boxes.append((*cost, box["name"], one["location"]))
    # Nothing for backups would make the sums too low, so say it.
    box = min(boxes, default=None)
    if box:
        print(f"Backups: Storage Box {box[2]}, {box[0]:.2f} a month, {box[1]:.2f} once.")
    else:
        print("NO PRICE for backups: the sums below are without them.")

    rows, gone = [], {}
    for server in ask("server-type"):
        for location in server["locations"]:
            cost = price(server, location["name"])
            if location["name"] not in places or cost is None:
                continue
            if server["memory"] < 2 or server["cpu_type"] != "shared":
                continue
            if not location["available"]:
                gone.setdefault((cost, server["name"]), []).append(location["name"])
                continue
            total = cost + IPV4 + (box[0] if box else 0)
            rows.append((total, cost, server, location["name"]))
    if not rows:
        sys.exit(f"Nothing can be had in {', '.join(places)} right now.")
    print("\nEUR a month, without VAT. Total = server + IPv4 + backups.\n")
    print(
        f"{'Server':<8}{'Where':<7}{'CPUs':>5}{'GB':>5}{'Disk':>6}{'Chip':>6}{'Server':>9}{'Total':>9}"
    )
    for total, cost, server, where in sorted(rows, key=lambda row: row[0])[:8]:
        print(
            f"{server['name']:<8}{where:<7}{server['cores']:>5}{server['memory']:>5.0f}"
            f"{server['disk']:>6}{server['architecture']:>6}{cost:>9.2f}{total:>9.2f}"
        )
    for (cost, name), where in sorted(gone.items())[:6]:
        print(f"Can't be had now: {name} at {cost:.2f}, in {', '.join(where)}")


if __name__ == "__main__":
    main()
