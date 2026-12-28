"""People with a browser, as far as HTTP goes: cookies, forms with their token, an address of their own."""

import http.client
import itertools
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

numbers = itertools.count(1)


class Answer:
    def __init__(self, answer, body, seconds):
        self.status, self.headers = answer.status, answer.headers
        self.body, self.seconds = body, seconds
        self.size = len(body) + len(str(answer.headers))

    @property
    def text(self):
        return self.body.decode("utf-8", errors="replace")


class Visitor:
    """Not for two threads at once. ``again()`` gives another connection of the same person."""

    def __init__(self, site, address=None, cookies=None):
        number = next(numbers)
        self.site = site
        self.address = address or f"10.{number >> 16 & 255}.{number >> 8 & 255}.{number & 255}"
        self.cookies = dict(cookies or {})
        self.connection = http.client.HTTPConnection("127.0.0.1", site.port, timeout=60)
        self.token, self.used = "", 0

    def again(self):
        other = Visitor(self.site, self.address, self.cookies)
        other.token = self.token
        return other

    def ask(self, method, path, data=None, headers=None):
        own = {"X-Forwarded-For": self.address, "Accept": "text/html", **(headers or {})}
        if self.cookies:
            own["Cookie"] = "; ".join(f"{name}={value}" for name, value in self.cookies.items())
        if data is not None:
            data = urlencode({**data, "csrfmiddlewaretoken": self.token}, doseq=True)
            own["Content-Type"] = "application/x-www-form-urlencoded"
        if time.monotonic() - self.used > 1:
            # The server closes one that's idle, and a browser would open another.
            self.connection.close()
        begun = time.perf_counter()
        try:
            self.connection.request(method, path, data, own)
            answer = self.connection.getresponse()
            found = Answer(answer, answer.read(), time.perf_counter() - begun)
        except (OSError, http.client.HTTPException):
            self.connection.close()  # The next one opens it again.
            raise
        finally:
            self.used = time.monotonic()
        for line in answer.headers.get_all("Set-Cookie", []):
            name, _, value = line.partition(";")[0].partition("=")
            self.cookies[name] = value
        if token := re.search(rb'name="csrfmiddlewaretoken" value="(\w+)"', found.body):
            self.token = token[1].decode()
        return found

    def get(self, path, **headers):
        return self.ask("GET", path, headers={n.replace("_", "-"): v for n, v in headers.items()})

    def post(self, path, data):
        return self.ask("POST", path, data)

    def close(self):
        self.connection.close()


def together(work, people):
    """All of them wait for the last one, and then begin at the same moment."""
    people = list(people)
    gate = threading.Barrier(len(people))

    def one(person):
        gate.wait()
        return work(person)

    with ThreadPoolExecutor(len(people)) as pool:
        return list(pool.map(one, people))
