"""What only the server needs. See production.py."""

from whitenoise.storage import CompressedManifestStaticFilesStorage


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
