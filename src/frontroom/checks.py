"""
What ``manage.py check`` says about Frontroom, and with ``--deploy`` about a site that goes public.

An error (E) is something that doesn't work, found by looking at it. A warning (W) is something that only
a person can judge. They read settings, models and addresses, and never the database, the cache or the
network. docs/checks.md has a part for each id.
"""

from django.apps import apps
from django.conf import settings
from django.core import checks
from django.template import TemplateDoesNotExist
from django.template.loader import get_template
from django.urls import NoReverseMatch, Resolver404, get_resolver, resolve, reverse
from wagtail import blocks
from wagtail.fields import StreamField

from .datablocks import DataBlock, DataPageMixin

TAG = "frontroom"
GUIDE = "https://github.com/vvangelovski/frontroom/blob/main/docs/checks.md"
# In the settings of the examples and of every new site, so everybody knows it.
KNOWN_KEY = "for-this-computer-only"


def error(number, message, hint, obj=None):
    return checks.Error(message, f"{hint} {GUIDE}#e{number}", obj, f"{TAG}.E{number}")


def warning(number, message, hint, obj=None):
    return checks.Warning(message, f"{hint} {GUIDE}#w{number}", obj, f"{TAG}.W{number}")


# What the site uses


def find_data_blocks(block, seen=None):
    """Those that editors can put in this one, at any depth."""
    seen = set() if seen is None else seen
    if id(block) in seen:
        return
    seen.add(id(block))
    if isinstance(block, DataBlock):
        yield block
    if isinstance(block, blocks.ListBlock):
        yield from find_data_blocks(block.child_block, seen)
    for child in getattr(block, "child_blocks", {}).values():
        yield from find_data_blocks(child, seen)


def data_blocks_of(model):
    for field in model._meta.get_fields():
        if isinstance(field, StreamField):
            yield from find_data_blocks(field.stream_block)


def pages_with_data():
    """[(page model, its data blocks)]"""
    from wagtail.models import Page

    models = [model for model in apps.get_models() if issubclass(model, Page)]
    found = [(model, list(data_blocks_of(model))) for model in models]
    return [(model, data) for model, data in found if data]


def takes_form(block):
    return bool(getattr(block.meta, "form_class", None))


def has_public_forms():
    return any(takes_form(block) for _, data in pages_with_data() for block in data)


def callbacks(patterns):
    for pattern in patterns:
        if hasattr(pattern, "url_patterns"):
            yield from callbacks(pattern.url_patterns)
        else:
            yield pattern.callback


def uses_site_patterns():
    """``look`` is only there for a site that has them."""
    from .views import look

    return any(callback is look for callback in callbacks(get_resolver().url_patterns))


# In every site


@checks.register(TAG)
def check_templates(app_configs, **kwargs):
    if not (pages_with_data() or uses_site_patterns()):
        return []
    try:
        get_template("frontroom/form.html")
    except TemplateDoesNotExist:
        return [
            error(
                "001",
                "Django doesn't find Frontroom's templates.",
                'Set "APP_DIRS": True in TEMPLATES, or add '
                "django.template.loaders.app_directories.Loader to its loaders.",
                "settings.TEMPLATES",
            )
        ]
    return []


@checks.register(TAG)
def check_pages(app_configs, **kwargs):
    from wagtail.models import Page

    found = []
    for model, data in pages_with_data():
        parents = model.__mro__
        if not any(takes_form(block) for block in data):
            continue
        if DataPageMixin in parents and parents.index(DataPageMixin) < parents.index(Page):
            continue
        found.append(
            error(
                "002",
                "This page can have a block with a form, and loses what visitors send with it.",
                f"Write class {model.__name__}(DataPageMixin, Page), the mixin first.",
                model,
            )
        )
    return found


@checks.register(TAG)
def check_link_to_data(app_configs, **kwargs):
    """frontroom/wagtail_hooks.py puts it in Wagtail's menu."""
    if not apps.is_installed("wagtail.admin"):
        return []
    try:
        reverse("admin:index")
    except NoReverseMatch:
        return [
            error(
                "003",
                "Wagtail's admin breaks: its menu has a link to Backroom, and Backroom has no address.",
                'Add path("data/", site_urls(admin.site)) to urlpatterns, from backroom. Django\'s '
                "own admin.site.urls will do too.",
                "settings.ROOT_URLCONF",
            )
        ]
    return []


@checks.register(TAG)
def check_addresses(app_configs, **kwargs):
    """The first match in ``urlpatterns`` wins, and nothing else says that another one is lost."""
    if not uses_site_patterns():
        return []
    found = []
    for shown, address, expected in [
        ("/cms/", "/cms/", "wagtailadmin_home"),
        ("/data/", "/data/", "admin:index"),
        ("/documents/", "/documents/1/a.pdf", "wagtaildocs_serve"),
        ("/look.css", "/look.css", "frontroom.views.look"),
    ]:
        try:
            match = resolve(address)
        except Resolver404:
            leads_to = "nothing"
        else:
            if expected in (match.view_name, match._func_path):
                continue
            leads_to = match._func_path
        found.append(
            error(
                "004",
                f"{shown} belongs to site_patterns(), and leads to {leads_to}.",
                "Give your own page or view another address, or don't use site_patterns(): "
                "docs/existing-site.md does without.",
                "settings.ROOT_URLCONF",
            )
        )
    return found


# With --deploy


@checks.register(TAG, deploy=True)
def check_demo(app_configs, **kwargs):
    found = []
    if getattr(settings, "FRONTROOM_DEMO", False):
        found.append(
            error(
                "101",
                "These are the settings of a demo, where everybody knows the passwords.",
                "Name the settings of your server in DJANGO_SETTINGS_MODULE.",
                "settings.FRONTROOM_DEMO",
            )
        )
    if KNOWN_KEY in (settings.SECRET_KEY, *settings.SECRET_KEY_FALLBACKS):
        found.append(
            error(
                "102",
                "This secret key is the one of every new site, so anybody can forge what this one signs.",
                "Make a long random one, and keep it out of git.",
                "settings.SECRET_KEY",
            )
        )
    return found


@checks.register(TAG, deploy=True)
def check_limit(app_configs, **kwargs):
    """``too_many`` counts in the default cache, by address."""
    if not has_public_forms():
        return []
    found = []
    backend = settings.CACHES.get("default", {}).get("BACKEND", "")
    if backend.endswith((".DummyCache", ".LocMemCache")):
        does = "never counts" if backend.endswith(".DummyCache") else "counts in each process alone"
        found.append(
            warning(
                "101",
                f"The limit on public forms {does}, with this cache.",
                "Use one that all processes share: Redis, Memcached, or DatabaseCache.",
                "settings.CACHES",
            )
        )
    has_proxy = settings.SECURE_PROXY_SSL_HEADER or settings.USE_X_FORWARDED_HOST
    if has_proxy and not any(name.endswith(".visitor_address") for name in settings.MIDDLEWARE):
        found.append(
            warning(
                "102",
                "There's a proxy in front, and maybe all visitors share one limit on public forms.",
                "Look whether REMOTE_ADDR is the visitor's address and not the proxy's.",
                "settings.MIDDLEWARE",
            )
        )
    return found


@checks.register(TAG, deploy=True)
def check_mail(app_configs, **kwargs):
    if not apps.is_installed("wagtail.admin"):
        return []
    found = []
    allowed = getattr(settings, "WAGTAIL_PASSWORD_MANAGEMENT_ENABLED", True)
    can_reset = getattr(settings, "WAGTAIL_PASSWORD_RESET_ENABLED", allowed)
    kind = settings.EMAIL_BACKEND.split(".")[-2]
    if can_reset and kind in ("console", "dummy", "filebased", "locmem"):
        found.append(
            warning(
                "103",
                "The page to log in offers a mail for a new password, and no mail leaves this server.",
                "Set EMAIL_BACKEND and EMAIL_HOST, or WAGTAIL_PASSWORD_RESET_ENABLED = False.",
                "settings.EMAIL_BACKEND",
            )
        )
    address = getattr(settings, "WAGTAILADMIN_BASE_URL", None) or ""
    if any(name in address for name in ("//localhost", "//127.0.0.1", "//example.com")):
        found.append(
            warning(
                "104",
                f"Links in Wagtail's mails lead to {address}.",
                "Set the address that people use.",
                "settings.WAGTAILADMIN_BASE_URL",
            )
        )
    return found


@checks.register(TAG, deploy=True)
def check_errors_are_told(app_configs, **kwargs):
    """Without DEBUG, Django itself only sends them to ADMINS."""
    if settings.LOGGING or settings.ADMINS or not settings.LOGGING_CONFIG:
        return []
    return [
        warning(
            "105",
            "When the site breaks for a visitor, nobody hears of it.",
            "Set LOGGING with a handler for the logger django, or ADMINS and mail.",
            "settings.LOGGING",
        )
    ]
