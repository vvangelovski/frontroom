"""
Pages that keep up by themselves, for guests and staff alike.

A page says what it depends on, as a few cheap values. An open page asks every few seconds for a
fingerprint of those, and loads itself again only when that's different. Turbo then changes only
what differs, so nobody loses their place. It needs nothing beside the ordinary server.
"""

from hashlib import sha256

from django.http import HttpResponse
from django.shortcuts import render


def live_page(request, template, depends_on, get_context, every=3):
    """
    ``depends_on`` is anything whose ``repr`` changes when the page should. ``get_context`` is only
    called when the whole page is needed.
    """
    stamp = sha256(repr(depends_on).encode()).hexdigest()[:20]
    if request.headers.get("X-Live"):
        response = HttpResponse(stamp, content_type="text/plain")
        response["X-Live"] = "1"
    else:
        context = {**get_context(), "live_stamp": stamp, "live_every": every}
        response = render(request, template, context)
    response["Cache-Control"] = "no-store, private"
    response["Vary"] = "X-Live, Cookie"
    return response
