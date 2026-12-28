"""What only the server needs. See production.py."""

from django.db import connection
from django.http import HttpResponse
from whitenoise.storage import CompressedManifestStaticFilesStorage


def health(get_response):
    """Answers /healthz, for any host name: "ok" if the database answers too."""

    def middleware(request):
        if request.path != "/healthz":
            return get_response(request)
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception:
            return HttpResponse("no database", status=503, content_type="text/plain")
        return HttpResponse("ok", content_type="text/plain")

    return middleware


def visitor_address(get_response):
    """
    Makes REMOTE_ADDR the address of the visitor again, instead of that of the web server in
    front. The last one in the header is the one that Caddy saw. Any before it can be made up.
    """

    def middleware(request):
        if seen := request.headers.get("X-Forwarded-For"):
            request.META["REMOTE_ADDR"] = seen.rsplit(",", 1)[-1].strip()
        return get_response(request)

    return middleware


class StaticFiles(CompressedManifestStaticFilesStorage):
    """
    Puts a code in the name of each file, so that browsers keep it until it changes. Scripts
    of others often name a source map that they come without; that's no reason to stop.
    """

    patterns = tuple(
        (files, tuple(rule for rule in rules if "sourceMappingURL" not in str(rule)))
        for files, rules in CompressedManifestStaticFilesStorage.patterns
    )
