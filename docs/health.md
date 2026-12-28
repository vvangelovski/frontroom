# Health and logs

For whoever looks after a site on a server. Everything here goes into the settings.

Two small pieces help with that. Both are off until you put them in `MIDDLEWARE`. Sites that
[`frontroom-deploy`](../src/frontroom/.agents/skills/frontroom-deploy/SKILL.md) puts on a server have them on.

```python
MIDDLEWARE = [
    "frontroom.middleware.health",
    "frontroom.middleware.request_id",
    # Yours after that.
]
```

## Is it there, and can it work

| Address | Asks | Answers |
| --- | --- | --- |
| `/livez` | Nobody | `ok`, as long as the process answers. If not, start it again |
| `/readyz` | The database and the cache | `ok`, or 503 and `not ready`. Send visitors elsewhere, or wait. Starting it again doesn't help |

Don't let whatever restarts the site look at `/readyz`: when the database is away for a minute, it would restart all processes
on top of that.

```python
FRONTROOM = {
    "READY_NEEDS": ["database", "cache"],  # As it is without this setting.
    "READY_SECONDS": 2,  # For each of them.
}
```

**The cache is in it** because Wagtail keeps the addresses of its pages there. When Redis was gone, every page with a link to
another gave an error, not only the forms that count in it. It costs little: with `DatabaseCache`, a few queries for each look.
Take it out only if you have tried your site without a cache. In `python lab/drills.py cache` you see how that goes.

**What it doesn't say.** Anybody can ask, so the answer never has a reason, a version or an address. The reason is in the log of
the server, under `frontroom.health`, once when something goes and once when it's back:

```
ERROR [-] frontroom.health: The database doesn't answer: OperationalError('connection failed: …')
WARNING [-] frontroom.health: The database answers again.
```

Each process asks at most once at a time. One that hangs takes a thread, not all of them. The first middleware answers for any
host name and without https, as load balancers ask. `/healthz` is an older name of `/readyz`.

A page or view of yours at one of these addresses can't be reached any more.

## Find the lines of one request

`request_id` gives each request a number. It's in the header `X-Request-ID` of the answer, in `request.request_id`, and with
this in each line that the request writes to the log:

```python
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "frontroom.middleware.RequestId"}},
    "formatters": {
        "line": {"format": "{levelname} [{request_id}] {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["request_id"],
            "formatter": "line",
        },
    },
    "root": {"handlers": ["console"], "level": "WARNING"},
}
```

Say a form breaks while it saves. The visitor sees an error page, and in the network tools of the browser:

```
HTTP/1.1 500 Internal Server Error
X-Request-ID: 3f9c0a62d1b74e58
```

In the log, `grep 3f9c0a62d1b74e58` finds what your own code said, and Django's line with the traceback after it:

```
ERROR [3f9c0a62d1b74e58] courses: The till doesn't answer
ERROR [3f9c0a62d1b74e58] django.request: Internal Server Error: /
```

A number that the visitor sends is ignored, since it could be anything. It's ordinary logging: a service that collects logs or
errors reads it from there, and none is needed.

## See that it works

With the site running, `curl http://localhost:8000/readyz` answers `ok`. Any other page, such as `curl -I http://localhost:8000/cms/login/`, has a
header `X-Request-ID`.

## Next

[Deployment](deployment.md), with backups and what was tried.
