"""A view for limits.py, as a middleware so that no site needs an address for it."""

import os

from django.http import HttpResponse

from frontroom.forms import too_many


def probe(get_response):
    def middleware(request):
        if request.path != "/limit-probe":
            return get_response(request)
        query = request.GET
        request.META["REMOTE_ADDR"] = query["who"]
        full = too_many(request, "probe", int(query["limit"]), int(query.get("seconds", 600)))
        return HttpResponse(f"{'refused' if full else 'taken'} {os.getpid()}")

    return middleware
