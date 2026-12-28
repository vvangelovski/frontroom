"""What the experiments need inside of the site: other addresses for visitors, and a count of queries."""

import os
import time

from django.db import connection
from django.http import HttpResponse

from frontroom.forms import too_many


def visitor_address(get_response):
    """As frontroom-deploy does behind Caddy, so that each visitor has a limit of their own."""

    def middleware(request):
        if seen := request.headers.get("X-Forwarded-For"):
            request.META["REMOTE_ADDR"] = seen.rsplit(",", 1)[-1].strip()
        return get_response(request)

    return middleware


def count_queries(get_response):
    def middleware(request):
        count, seconds = 0, 0

        def note(execute, sql, params, many, context):
            nonlocal count, seconds
            begun = time.perf_counter()
            try:
                return execute(sql, params, many, context)
            finally:
                count += 1
                seconds += time.perf_counter() - begun

        with connection.execute_wrapper(note):
            response = get_response(request)
        response["X-Queries"] = str(count)
        response["X-Query-Ms"] = f"{seconds * 1000:.1f}"
        return response

    return middleware


def limit_probe(get_response):
    """For limits.py. Nothing but the limit is measured."""

    def middleware(request):
        if request.path != "/limit-probe":
            return get_response(request)
        query = request.GET
        full = too_many(request, "probe", int(query["limit"]), int(query.get("seconds", 600)))
        return HttpResponse(f"{'refused' if full else 'taken'} {os.getpid()}")

    return middleware
