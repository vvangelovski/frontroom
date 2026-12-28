# System checks

For everyone who puts Frontroom in a site or puts a site online. These commands look at the settings and the code, and say what's
missing:

```sh
python manage.py check                      # runs by itself with migrate and runserver too
python manage.py check --tag frontroom      # only what's below
python manage.py check --deploy             # on the server, or with its settings
```

Ours read settings, models and addresses. They change nothing, and ask no database, cache or network. So they can't say
whether the mail server answers or the cache has its table.

- **E** is an error: it doesn't work, and the check has seen it.
- **W** is a warning: it may be right for you, and only you can tell. Is it? Then put its id in `SILENCED_SYSTEM_CHECKS`,
  such as `"frontroom.W102"`.

With `--deploy`, name the settings of the server. Otherwise you check those of your own computer:

```sh
DJANGO_SETTINGS_MODULE=config.production python manage.py check --deploy
```

## Before you install it

A command of Django can't tell you yet. This shows what you have, and what pip would change:

```sh
python -c "import sys, django, wagtail; print(sys.version.split()[0], django.__version__, wagtail.__version__)"
pip install --dry-run frontroom
python manage.py check
```

You need Python 3.12 or later, Django 5.2 to 6.1, and Wagtail 8.1. Does the last line of the dry run want another Wagtail or
Django? Then upgrade that first, by itself. Is something wrong before you begin? Correct that first too.

If no command starts after installing, the message says which app or module is missing. `frontroom` and `backroom` both
have to be in `INSTALLED_APPS`: [the guide](existing-site.md#add-it) has the order.

## What Django says already

| Missing | Says |
| --- | --- |
| The context processor `request` | `admin.W411` |
| The context processors `auth` or `messages` | `admin.E402`, `admin.E404` |
| The middleware for sessions, logins or messages | `admin.E410`, `admin.E408`, `admin.E409` |
| `DEBUG`, the hosts, https and cookies on a server | `security.*`, with `--deploy` |

## In every site

### E001

Django doesn't find Frontroom's templates, so a page with a data block breaks. `TEMPLATES` needs `"APP_DIRS": True`, or
`django.template.loaders.app_directories.Loader` in a list of loaders of your own.

### E002

Editors can put a block with a form on this page, but the page doesn't take the form: visitors send it, see the page again,
and nothing is saved. The mixin has to be there, and be first:

```python
class HomePage(DataPageMixin, Page):
```

### E003

Frontroom adds a link to Backroom to Wagtail's menu. Without an address for Backroom, every page of Wagtail's admin breaks.
Add `path("data/", site_urls(admin.site))` with `site_urls` from `backroom`, at any address. Django's own `admin.site.urls`
will do too.

### E004

Only for a site with `site_patterns()`, as `frontroom new` makes. Another page or view of yours has one of its addresses:
`/cms/`, `/data/`, `/documents/` or `/look.css`. The first in `urlpatterns` wins, and the message says which one that is. Give
yours another address, or do without `site_patterns()`, as in [the guide for a site that you have](existing-site.md).

## With `--deploy`

### E101

These are the settings of `frontroom demo`. Its accounts have a password that everyone knows.

### E102

The secret key is `for-this-computer-only`, from the settings of a new site. Everybody can read it there, and make links and
cookies that your site takes for its own. Make another one, and keep it out of git:

```sh
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

### W101

Public forms take 20 from an address in ten minutes, and count them in the cache `default`. This one counts in each process
alone, so four processes take up to 80. `DummyCache` never counts.

With a cache that they share, the limit is strict, also for forms that come at the same moment. Two processes, 40 forms at
once, ten times over: 20 went through each time, with `DatabaseCache` on PostgreSQL and with Redis. `python lab/limits.py` in
the repository measures it again. So `DatabaseCache`, which `frontroom-deploy` uses, is enough, and there's no need for Redis.

- Each form is forgotten ten minutes after it came. Refused ones don't count.
- `DatabaseCache` forgets some of them once it has 300 entries, unless `OPTIONS` has a higher `MAX_ENTRIES`. The settings of
  `frontroom-deploy` say 10,000.
- `FileBasedCache` isn't strict: it can take a few more from somebody who sends them at the same moment.
- When the cache doesn't answer, forms do neither: the visitor gets an error, and nothing is saved.

### W102

`SECURE_PROXY_SSL_HEADER` or `USE_X_FORWARDED_HOST` says that there's a proxy in front. Public forms count by `REMOTE_ADDR`. If
that's the address of the proxy, all visitors share one limit, and one of them can use it up for everyone.

- `frontroom-deploy` brings a middleware for this,
  [`visitor_address`](../src/frontroom/.agents/skills/frontroom-deploy/assets/config/server.py). It takes the **last** address
  in `X-Forwarded-For`, the one that your own proxy has seen. Those before it come from the visitor, who can write anything
  there. The check knows a middleware by that name.
- It's only right if nothing but your proxy can reach the site, and if there's one proxy. With two, such as Cloudflare in
  front of Caddy, let the inner one pass on the address that it has worked out.
- Some servers set `REMOTE_ADDR` themselves, such as Uvicorn with `--proxy-headers` or nginx by way of uWSGI. Then silence this.

On your own computer there's no proxy, and nothing to do: `REMOTE_ADDR` is right, and nobody looks at the header.

### W103

Wagtail's page to log in offers a mail to people who forgot their password, and this backend sends none: it writes them to the
log, a file or nowhere. Set `EMAIL_BACKEND` and `EMAIL_HOST`, or take the offer away with
`WAGTAIL_PASSWORD_RESET_ENABLED = False`. Wagtail also sends mails when somebody asks for a page to be looked at.

`python manage.py sendtestemail you@example.org` tries it. The check never sends one.

### W104

`WAGTAILADMIN_BASE_URL` is in every link of those mails, and it leads to the reader's own computer.

### W105

Without `DEBUG`, Django tells `ADMINS` about errors by mail and nobody else. There are none here, and no `LOGGING`. An
`AdminEmailHandler` or `StreamHandler` for the logger `django` will do. Something else that collects errors, such as Sentry, isn't
seen by this check: silence it then.

## Not checked

- **Uploads.** Without `DEBUG`, `site_patterns()` doesn't show what's in `MEDIA_ROOT`. The web server in front has to, and
  has to refuse `/media/documents/`, because Wagtail checks who may see those.
- **The rule in your styles** for the field that only programs fill in. Without it people see *Leave this empty*.
- **Whether the cache, the database and the mail server answer.** For the first two there's
  [an address](health.md) that you can turn on.

## Next

Something else is wrong? [Troubleshooting](README.md#troubleshooting). Ready for a server? [Deployment](deployment.md).
