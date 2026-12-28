"""
For whoever looks after a site. Nothing here is on until it's in ``MIDDLEWARE``::

    MIDDLEWARE = [
        "frontroom.middleware.health",      # /livez and /readyz.
        "frontroom.middleware.request_id",  # A number for each request, in the log and the answer.
        ...
    ]

docs/health.md has the rest.
"""

import logging
import secrets
from concurrent.futures import Future
from contextvars import ContextVar
from threading import Lock, Thread

from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.db import connection
from django.http import HttpResponse

from .conf import setting

logger = logging.getLogger("frontroom.health")
LIVE = "/livez"
READY = ("/readyz", "/healthz")  # The second is the older name, from frontroom-deploy.


def ask_database():
    # Runs in a thread of its own, so this is a new connection, and nobody else has it.
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    finally:
        connection.close()


def ask_cache():
    mark = secrets.token_hex(4)
    cache.set("frontroom-ready", mark, 30)
    # Somebody else's mark is as good. Memcached says nothing when it's gone, and gives nothing.
    if cache.get("frontroom-ready") is None:
        raise ConnectionError("The cache forgets what it's given.")


class Need:
    """Something that the site can't do without. Asked once at a time, however many want to know."""

    def __init__(self, name, ask):
        self.name, self.ask = name, ask
        self.lock, self.asked, self.was_there = Lock(), None, True

    def run(self, asked):
        try:
            self.ask()
        except Exception as error:
            asked.set_exception(error)
        else:
            asked.set_result(True)

    def is_there(self, seconds):
        with self.lock:
            # One that hangs isn't asked again until it's through, or each look would leave a thread.
            if self.asked is None or self.asked.done():
                self.asked = Future()
                Thread(target=self.run, args=[self.asked], daemon=True).start()
            asked = self.asked
        try:
            asked.result(seconds)
        except Exception as error:  # Also that it took too long.
            self.tell(False, error)
            return False
        self.tell(True)
        return True

    def tell(self, is_there, error=None):
        """Once when it goes and once when it's back, not at each look."""
        with self.lock:
            changed, self.was_there = is_there != self.was_there, is_there
        if changed and is_there:
            logger.warning("The %s answers again.", self.name)
        elif changed:
            logger.error("The %s doesn't answer: %r", self.name, error)


NEEDS = {"database": Need("database", ask_database), "cache": Need("cache", ask_cache)}


def health(get_response):
    """
    ``/livez`` says that this process answers, and asks nobody. ``/readyz`` asks what's in
    ``FRONTROOM["READY_NEEDS"]``, and says 503 if one is gone. Put it first: then it works for every
    host name, without https, and costs no session.
    """

    if unknown := set(setting("READY_NEEDS")) - set(NEEDS):
        raise ImproperlyConfigured(f'FRONTROOM["READY_NEEDS"] can\'t have {sorted(unknown)}.')
    needs = [NEEDS[name] for name in setting("READY_NEEDS")]

    def middleware(request):
        if request.path == LIVE:
            return say("ok")
        if request.path not in READY:
            return get_response(request)
        # All of them, so that the log names each one.
        found = [need.is_there(setting("READY_SECONDS")) for need in needs]
        # Anybody can ask, so it doesn't say what's wrong. The log does.
        return say("ok") if all(found) else say("not ready", 503)

    return middleware


def say(text, status=200):
    headers = {"Cache-Control": "no-store"}
    return HttpResponse(text, status=status, content_type="text/plain", headers=headers)


current = ContextVar("frontroom_request_id", default="-")


def request_id(get_response):
    """Its number is always one of our own. One that a visitor sends could be anything."""

    def middleware(request):
        request.request_id = secrets.token_hex(8)
        before = current.set(request.request_id)
        try:
            response = get_response(request)
        finally:
            current.reset(before)
        response["X-Request-ID"] = request.request_id
        return response

    return middleware


class RequestId(logging.Filter):
    """Gives a format ``{request_id}``. It's ``-`` outside of a request."""

    def filter(self, record):
        record.request_id = current.get()
        return True
