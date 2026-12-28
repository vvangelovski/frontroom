# One whole site: a tool library

People look for a tool and ask to borrow it. Somebody says yes in Backroom, and the tool shows as lent.
Start with

```sh
frontroom new ~/sites/borrow --name "Borrow a Drill" --data tools --data-label "Tools"
```

Every file below that names a path is complete, except where it says "change".

## The spec, in short

- **Records**: tool (name, about, on the website, our own note), loan (tool, name, email, status).
- **Statuses of a loan**: asked for, lent, back, refused. The lender moves it on. Strangers see only their own.
- **People**: lender (Backroom: loans and tools), writer (Wagtail), admin (both).
- **Strangers send**: a request for a tool. They get a page that shows the answer.
- **Must hold**: a tool is lent to one person at a time.
- **Must never show**: tools that aren't listed, our note, who has borrowed what.
- **Not now**: dates, reminders, email.

## The records

`tools/models.py`

```python
from django.db import models
from django.urls import reverse
from django.utils.crypto import get_random_string


def make_code():
    return get_random_string(20)


class ToolQuerySet(models.QuerySet):
    def public(self):
        """The one place that says what strangers may see."""
        return self.filter(is_listed=True)

    def with_lent(self):
        lent = Loan.objects.filter(tool=models.OuterRef("pk"), status=Loan.Status.LENT)
        return self.annotate(is_lent=models.Exists(lent))


class Tool(models.Model):
    name = models.CharField(max_length=80)
    slug = models.SlugField(max_length=90, unique=True)
    about = models.TextField(blank=True)
    is_listed = models.BooleanField("on the website", default=True)
    note = models.TextField("our own note", blank=True, help_text="Never on the website.")

    objects = ToolQuerySet.as_manager()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("tool", args=[self.slug])


class Loan(models.Model):
    class Status(models.TextChoices):
        ASKED = "asked", "Asked for"
        LENT = "lent", "Lent"
        BACK = "back", "Back"
        REFUSED = "refused", "Refused"

    tool = models.ForeignKey(Tool, models.PROTECT, related_name="loans")
    name = models.CharField(max_length=100)
    email = models.EmailField()
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.ASKED, editable=False
    )
    # The address of the public page. A number could be guessed.
    code = models.CharField(max_length=20, unique=True, default=make_code, editable=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]
        permissions = [("lend_loan", "Can lend and take back")]
        constraints = [
            # Holds whatever sends the data, and when two people press at once.
            models.UniqueConstraint(
                fields=["tool"], condition=models.Q(status="lent"), name="one_loan_at_a_time"
            )
        ]

    def __str__(self):
        return f"{self.tool} for {self.name}"

    def get_absolute_url(self):
        return reverse("loan", args=[self.code])
```

## Backroom

An ordinary `ModelAdmin`. A status changes with a button and never through the form, so each change is
checked and logged.

`tools/admin.py`

```python
from django.contrib import admin, messages
from django.db import IntegrityError, transaction

from backroom.actions import action

from .models import Loan, Tool


@admin.register(Tool)
class ToolAdmin(admin.ModelAdmin):
    icon = "wrench"
    list_display = ["name", "is_listed"]
    list_filter = ["is_listed"]
    search_fields = ["name", "about"]
    prepopulated_fields = {"slug": ["name"]}

    def view_on_site(self, tool):
        return tool.get_absolute_url() if tool.is_listed else None


@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    icon = "calendar"
    list_display = ["name", "tool", "status", "created"]
    list_filter = ["status", "tool"]
    list_select_related = ["tool"]
    search_fields = ["name", "email", "tool__name"]
    readonly_fields = ["status"]
    status_labels = {
        "status": {"asked": "warning", "lent": "success", "back": "neutral", "refused": "neutral"}
    }
    row_actions = object_actions = ["lend", "take_back", "refuse"]

    def may_move(self, request, loan, status):
        # Without a loan, Backroom asks whether the button can show at all.
        return request.user.has_perm("tools.lend_loan") and (loan is None or loan.status == status)

    def has_lend_permission(self, request, obj=None):
        return self.may_move(request, obj, Loan.Status.ASKED)

    has_refuse_permission = has_lend_permission

    def has_take_back_permission(self, request, obj=None):
        return self.may_move(request, obj, Loan.Status.LENT)

    def move(self, request, loan, status):
        loan.status = status
        try:
            with transaction.atomic():
                loan.save()
        except IntegrityError:
            self.message_user(request, f"{loan.tool} is lent already.", messages.ERROR)
            return
        self.log_change(request, loan, f"{loan.get_status_display()}.")
        self.message_user(request, f"{loan}: {loan.get_status_display()}")

    @action(description="Lend", permissions=["lend"])
    def lend(self, request, loan):
        self.move(request, loan, Loan.Status.LENT)

    @action(description="It’s back", permissions=["take_back"])
    def take_back(self, request, loan):
        self.move(request, loan, Loan.Status.BACK)

    @action(description="Refuse", permissions=["refuse"])
    def refuse(self, request, loan):
        self.move(request, loan, Loan.Status.REFUSED)
```

`tools/dashboard.py`

```python
from django.urls import reverse

from backroom.dashboard import Number, Table

from .models import Loan


def home(request):
    if not request.user.has_perm("tools.view_loan"):
        return []
    page = reverse("admin:tools_loan_changelist")
    asked = Loan.objects.filter(status="asked").select_related("tool").order_by("created")
    return [
        Number("To answer", asked.count(), url=f"{page}?status__exact=asked"),
        Number(
            "Lent now",
            Loan.objects.filter(status="lent").count(),
            url=f"{page}?status__exact=lent",
        ),
        Table(
            "To answer",
            ["Who", "Tool"],
            [
                [(loan.name, reverse("admin:tools_loan_change", args=[loan.pk])), loan.tool]
                for loan in asked[:10]
            ],
            empty="Nobody is waiting.",
        ),
    ]
```

In `config/settings.py`, change `BACKROOM`: add `"HOME": "tools.dashboard.home"`, and in `SIDEBAR` put
`{"title": "Lending", "items": ["tools.Loan", "tools.Tool"]}` where it says "Your models here".

## The website

`website/forms.py`

```python
from django import forms

from frontroom.forms import PublicFormMixin
from tools.models import Loan


class ToolFilter(forms.Form):
    q = forms.CharField(required=False, label="Search", max_length=100)


class LoanForm(PublicFormMixin, forms.ModelForm):
    class Meta:
        model = Loan
        # Named one by one: a status or a price must not get in from outside.
        fields = ["tool", "name", "email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tool"].queryset = self.records

    def get_success_url(self, loan):
        return loan.get_absolute_url()
```

`website/blocks.py`

```python
from django.db.models import Q
from wagtail import blocks

from frontroom.datablocks import DataBlock
from tools.models import Tool

from .forms import LoanForm, ToolFilter


class ToolsBlock(DataBlock):
    heading = blocks.CharBlock(default="Tools", max_length=100)

    def get_records(self, value, request):
        return Tool.objects.public().with_lent()

    def filter_records(self, records, filters):
        for word in filters["q"].split()[:8]:
            records = records.filter(Q(name__icontains=word) | Q(about__icontains=word))
        return records

    class Meta:
        icon = "list-ul"
        label = "Tools"
        description = "Every listed tool, with a search and a form to ask for one."
        template = "website/blocks/tools.html"
        filter_class = ToolFilter
        form_class = LoanForm
```

In `website/models.py`, change `body`: import `ToolsBlock` from `.blocks` and add `("tools", ToolsBlock())`.

`website/templates/website/blocks/tools.html`

```html
<h2>{{ value.heading }}</h2>
<form class="filters" action="#block-{{ block_id }}">
  {% include "frontroom/fields.html" with form=filters %}
  <button>Search</button>
</form>
<ul class="cards">
  {% for tool in records %}
  <li>
    <h3><a href="{{ tool.get_absolute_url }}">{{ tool.name }}</a></h3>
    <p>{{ tool.about }}</p>
    <p class="quiet">{% if tool.is_lent %}Lent at the moment{% else %}Here now{% endif %}</p>
  </li>
  {% empty %}
  <li>We don’t have that one. Try another word.</li>
  {% endfor %}
</ul>
{% include "frontroom/form.html" with title="Borrow one" button="Ask for it" %}
```

`website/views.py`

```python
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache

from tools.models import Loan, Tool


def tool(request, slug):
    found = get_object_or_404(Tool.objects.public().with_lent(), slug=slug)
    return render(request, "website/tool.html", {"tool": found})


@never_cache
def loan(request, code):
    found = get_object_or_404(Loan.objects.select_related("tool"), code=code)
    return render(request, "website/loan.html", {"loan": found})
```

`website/templates/website/tool.html`

```html
{% extends "frontroom/base.html" %}
{% block title %}{{ tool.name }}{% endblock %}
{% block content %}
<div class="opening">
  <h1>{{ tool.name }}</h1>
  <p class="intro">{% if tool.is_lent %}Lent at the moment.{% else %}Here now.{% endif %}</p>
</div>
<div class="part part-text">
  {{ tool.about|linebreaks }}
  <p><a class="button" href="/?tool={{ tool.pk }}">Borrow it</a></p>
</div>
{% endblock %}
```

`website/templates/website/loan.html`

```html
{% extends "frontroom/base.html" %}
{% block title %}Your request{% endblock %}
{% block head %}<meta name="robots" content="noindex"><meta name="referrer" content="no-referrer">{% endblock %}
{% block content %}
<div class="opening">
  <h1>{{ loan.tool }}: {{ loan.get_status_display|lower }}</h1>
  <p class="intro">Keep the address of this page. It shows our answer.</p>
</div>
{% endblock %}
```

In `config/urls.py`, change `urlpatterns`: import `path` and `website.views`, and put these above
`*site_patterns(admin.site)`:

```
path("tools/<slug:slug>/", views.tool, name="tool"),
path("loans/<str:code>/", views.loan, name="loan"),
```

## Something to look at

`tools/management/commands/seed_tools.py`

```python
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify

from frontroom.seeding import check_debug, make_group, make_user
from tools.models import Loan, Tool

TOOLS = [
    ("Hammer drill", "For the one shelf that goes into concrete."),
    ("Tile cutter", "Straight cuts up to sixty centimetres."),
    ("Extension ladder", "Six metres. Bring somebody to hold it."),
    ("Wallpaper steamer", "Four rooms on one weekend, if you start early."),
]


class Command(BaseCommand):
    help = "Fill the tool library. Makes the accounts admin and lender."

    @transaction.atomic
    def handle(self, **options):
        check_debug()
        if Tool.objects.exists():
            raise CommandError("There are tools already.")
        make_group("Lender", {"tools.loan": "view change lend", "tools.tool": "view add change"})
        make_user("admin", "Ada Admin", superuser=True)
        make_user("lender", "Lena Lender", ["Lender"], staff=True)
        tools = [Tool.objects.create(name=n, slug=slugify(n), about=a) for n, a in TOOLS]
        Tool.objects.create(name="Broken sander", slug="broken-sander", is_listed=False)
        Loan.objects.create(tool=tools[0], name="Noor Haddad", email="noor@example.com")
        Loan.objects.create(
            tool=tools[2], name="Sam Okafor", email="sam@example.com", status="lent"
        )
        self.stdout.write("Added the tools, and the accounts admin and lender.")
```

In `website/management/commands/seed_website.py`, change the `body` of the first page to
`[("tools", {"heading": "Find a tool"})]`.

## The tests

`GeneralChecks` follows every link and tries every admin page with every role. Yours are what's in the
spec under "Must hold" and "Must never show".

`website/tests.py`

```python
from django.test import TestCase

from frontroom.testing import GeneralChecks, SiteChecks
from tools.models import Loan, Tool

from .models import ContentPage

SEEDS = ["seed_tools", "seed_website"]


class Checks(GeneralChecks, TestCase):
    seeds = SEEDS
    roles = {"admin": ["/cms/", "/data/"], "lender": ["/data/"], "writer": ["/cms/"]}
    hidden = ["Broken sander", "Noor Haddad", "sam@example.com"]


class LendingTests(SiteChecks, TestCase):
    seeds = SEEDS

    def ask(self, tool, **changes):
        sent = {
            "block": ContentPage.objects.get(slug="home").body[0].id,
            "tool": tool.pk,
            "name": "Gita Rao",
            "email": "gita@example.com",
            **changes,
        }
        return self.client.post("/", sent, follow=True)

    def test_from_the_request_to_the_answer(self):
        tool = Tool.objects.get(slug="tile-cutter")
        page = self.ask(tool, status="lent")
        self.assertContains(page, "asked for")
        loan = Loan.objects.get(name="Gita Rao")
        self.log_in("lender")
        self.press(loan, "Lend")
        self.assertEqual(loan.status, "lent")
        self.assertContains(self.client.get(loan.get_absolute_url()), "lent")

    def test_one_tool_is_lent_once(self):
        tool = Tool.objects.get(slug="extension-ladder")
        self.ask(tool)
        loan = Loan.objects.get(name="Gita Rao")
        self.log_in("lender")
        self.press(loan, "Lend")
        self.assertEqual(loan.status, "asked")

    def test_a_tool_that_is_not_listed(self):
        tool = Tool.objects.get(slug="broken-sander")
        self.assertEqual(self.ask(tool).status_code, 422)
        self.assertEqual(self.client.get(tool.get_absolute_url()).status_code, 404)

    def test_programs_that_fill_in_everything(self):
        tool = Tool.objects.get(slug="tile-cutter")
        self.assertEqual(self.ask(tool, leave_empty="x").status_code, 422)
```

Then

```sh
python manage.py makemigrations tools website
python manage.py migrate
python manage.py seed_tools && python manage.py seed_website
python manage.py test website
```
