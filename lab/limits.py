"""
What the limit on public forms really does, with two processes that share a cache::

    python lab/limits.py             # DatabaseCache, as frontroom-deploy sets it
    python lab/limits.py --redis

Prints one line of JSON for each question. It takes about half a minute.
"""

import argparse
import json
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from servers import ROOT, Postgres, Redis, Site

# Runs in the processes of the site, so that nothing else than the limit is measured.
PROBE = "limit_probe.probe"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--redis", action="store_true")
    parser.add_argument("--rounds", type=int, default=10)
    given = parser.parse_args()
    postgres, cache, site = Postgres(), None, None
    try:
        cache = Redis() if given.redis else None
        site = Site(ROOT / "tests/courses_site", postgres, cache=cache, middleware=[PROBE]).start()
        measure(site, postgres, cache, given.rounds)
    finally:
        for one in (site, cache, postgres):
            if one:
                one.close()


def send(site, **query):
    import http.client

    connection = http.client.HTTPConnection("127.0.0.1", site.port, timeout=30)
    path = "/limit-probe?" + "&".join(f"{name}={value}" for name, value in query.items())
    connection.request("POST", path)
    answer = connection.getresponse()
    said = answer.read().decode()
    connection.close()
    return answer.status, said


def together(count, work):
    """All of them wait for the last one, and then begin."""
    gate = threading.Barrier(count)

    def one(number):
        gate.wait()
        return work(number)

    with ThreadPoolExecutor(count) as pool:
        return list(pool.map(one, range(count)))


def say(question, **found):
    print(json.dumps({"question": question, **found}), flush=True)


def measure(site, postgres, cache, rounds):
    kind = "redis" if cache else "database"

    found = [send(site, who="one", limit=20) for _ in range(30)]
    taken = sum(said.split()[0] == "taken" for _, said in found)
    workers = Counter(said.split()[1] for _, said in found)
    say("30 one after another, limit 20", cache=kind, taken=taken, processes=len(workers))

    found = [send(site, who=f"other{n}", limit=20)[1].split()[0] for n in range(5)]
    say("5 other addresses after that", cache=kind, taken=found.count("taken"))

    taken = []
    for number in range(rounds):
        found = together(40, lambda _, n=number: send(site, who=f"crowd{n}", limit=20))
        taken.append(sum(said.startswith("taken") for _, said in found))
    say("40 at the same moment, limit 20", cache=kind, taken_in_each_round=taken)

    # A window of four seconds, and somebody who sends one form every two seconds.
    begun, found = time.monotonic(), []
    for _ in range(8):
        found.append(send(site, who="slow", limit=3, seconds=4)[1].split()[0])
        time.sleep(2)
    say(
        "one every 2 s, at most 3 in 4 s",
        cache=kind,
        answers=found,
        seconds=round(time.monotonic() - begun),
    )

    send(site, who="gone", limit=20)
    if cache:
        cache.close()
    else:
        site.sql("DROP TABLE django_cache")
    begun = time.monotonic()
    status, _ = send(site, who="gone", limit=20)
    say("the cache is gone", cache=kind, status=status, seconds=round(time.monotonic() - begun, 2))


if __name__ == "__main__":
    main()
