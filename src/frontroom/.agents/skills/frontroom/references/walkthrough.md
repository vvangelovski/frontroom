<!-- A copy of docs/tutorial.md, written by tests/tutorial.py. Change that one. -->
# Tutorial: a tool library

Neighbours look for a tool on a website and ask to borrow it. Staff lend it, and the website shows that it's
lent. You build all of that here, in seven steps: the models, the admin for staff, a page with a search and a
form, and tests.

**Who it's for:** you know Django's models, `admin.py` and templates. You don't need to know Wagtail.

**What it takes:** Python 3.12 or later, a terminal and a browser. No Node, no Docker and no database server.
Everything goes into one new folder. Do you have a Wagtail site already? Then
[add a block to that](https://github.com/vvangelovski/frontroom/blob/main/docs/existing-site.md) instead.

Our tests follow this page: they write each file, apply each change and run each command as it stands here.

## What the site has to do

It helps to write this down before the models. A new site has a file for it, `SPEC.md`. For the tool library:

- **Records**: a tool (name, about, on the website or not, our own note) and a loan (tool, name, email, status).
- **Statuses of a loan**: asked for, lent, back, refused. Staff move it on.
- **People**: `lender` looks after tools and loans, `writer` writes the pages, `admin` does both. Visitors have no account.
- **Must hold**: a tool is lent to one person at a time.
- **Must never show**: tools that aren't listed, our own note, and who has borrowed what.
- **Not now**: dates, reminders and email.

## 1. Create the project and start it

In a folder for your projects:

```sh
mkdir tool-library
cd tool-library
python3 -m venv .venv
. .venv/bin/activate
python -m pip install frontroom
frontroom new library --name "Borrow a Drill" --data tools --data-label "Tools"
cd library
```

On Windows, use `py -m venv .venv` and `.venv\Scripts\activate`. `library` is now a complete Django project: `website`
has the pages, and `tools` is an empty app for your models. The command suggests a second environment inside that folder.
You don't need one, because the one you made is active.

Create the database, and fill the site with two pages and two accounts:

```sh
python manage.py makemigrations
python manage.py migrate
python manage.py seed_website
```

```text
Made the website, and the account writer. The password is example.
```

It also makes `admin`, with the same password. Start the site, and leave it running:

```sh
python manage.py runserver
```

**You should see** a page called *Borrow a Drill* at <http://localhost:8000/>. For all other commands, open a second
terminal in the folder `library`, and activate the environment there too: `. ../.venv/bin/activate`.

## 2. Define the records

Replace the empty models file. These are ordinary Django models. Nothing in them comes from Frontroom:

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

Two things to notice:

- `public()` is the only place that says what visitors may see. The list, the form and the page of a tool will all use it.
- The constraint keeps a tool from being lent twice, whoever changes the data and even if two people press at the
  same moment.

Now a command with something to look at. One tool isn't listed on the website, so that you can check later that it stays
private:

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
    help = "Fill the tool library. Makes the account lender."

    @transaction.atomic
    def handle(self, **options):
        check_debug()
        if Tool.objects.exists():
            raise CommandError("There are tools already.")
        make_group("Lender", {"tools.loan": "view change lend", "tools.tool": "view add change"})
        make_user("lender", "Lena Lender", ["Lender"], staff=True)
        tools = [Tool.objects.create(name=n, slug=slugify(n), about=a) for n, a in TOOLS]
        Tool.objects.create(name="Broken sander", slug="broken-sander", is_listed=False)
        Loan.objects.create(tool=tools[0], name="Noor Haddad", email="noor@example.com")
        Loan.objects.create(
            tool=tools[2], name="Sam Okafor", email="sam@example.com", status="lent"
        )
        self.stdout.write("Added the tools, and the account lender. The password is example.")
```

```sh
python manage.py makemigrations tools
python manage.py migrate
python manage.py seed_tools
```

```text
Added the tools, and the account lender. The password is example.
```

## 3. Give staff their admin

Staff work in [Django Backroom](https://django-backroom.readthedocs.io/), which reads your `admin.py`. This is an
ordinary `ModelAdmin`, with a few additions from Backroom: icons, coloured statuses, and buttons. A status changes with a
button and never through the form, so each change is checked and logged:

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
        return None  # Its page on the website comes in step 4.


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

The first page for staff shows who is waiting:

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

Add that page and a menu to the settings. In the changes on this page, add the lines that start with `+` and remove those with
`-`, without the sign itself:

```diff
--- a/config/settings.py
+++ b/config/settings.py
@@ -31,4 +31,5 @@ INSTALLED_APPS = [
     "django.contrib.messages",
     "django.contrib.staticfiles",
+    "wagtail.sites",
     "wagtail.users",
     "wagtail.snippets",
@@ -97,4 +98,5 @@ FRONTROOM = {
 }
 BACKROOM = {
+    "HOME": "tools.dashboard.home",
     "ACCENT": "#0a7c78",
     "SIDEBAR_COLOR": "#302161",
@@ -117,5 +119,5 @@ BACKROOM = {
             ],
         },
-        # Your models here.
+        {"title": "Lending", "items": ["tools.Loan", "tools.Tool"]},
         {"title": "Access", "items": ["auth.User", "auth.Group"]},
     ],
```

The line with `wagtail.sites` is for Wagtail. A site made with 0.1.0b1 doesn't have it, and without it the list of all pages
breaks for `admin`.

```sh
python manage.py check
```

```text
System check identified no issues (0 silenced).
```

**Check who may do what.** The password is `example` for everyone. Log out in between, or use a private window:

| Go to | As | You should see |
| --- | --- | --- |
| <http://localhost:8000/data/> | nobody | The page to log in |
| the same | `lender` | *To answer* with Noor Haddad, and a menu with *Loans* and *Tools*. No users or groups |
| *Loans*, then Noor Haddad | `lender` | The buttons *Lend* and *Refuse*. The status is text that nobody can type over |
| <http://localhost:8000/data/> | `writer` | Wagtail, at `/cms/`. Writers don't get into the data |

The group *Lender* in `seed_tools` has these permissions. They are Django's own, and you can change them in Backroom as `admin`.

## 4. Put the tools on a page

**A form for the search, and one for the request.** `PublicFormMixin` makes a form ready for strangers. `self.records` is
what the block shows, so nobody can ask for a tool that isn't listed:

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

**The block** connects your records, those two forms and a template:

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

**Let editors use it.** Add it to the blocks of the page:

```diff
--- a/website/models.py
+++ b/website/models.py
@@ -8,4 +8,6 @@ from wagtail.models import Page
 from frontroom.datablocks import DataPageMixin

+from .blocks import ToolsBlock
+

 class ContentPage(DataPageMixin, Page):
@@ -15,4 +17,5 @@ class ContentPage(DataPageMixin, Page):
             ("text", blocks.RichTextBlock()),
             ("picture", ImageBlock()),
+            ("tools", ToolsBlock()),
         ],
         blank=True,
```

`DataPageMixin` is there already. It's what takes the form when a visitor sends it.

**A page for one tool and one for a request.** These are ordinary Django views. The address of a request has a random code in
it, so that only the person who asked can find it:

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
{% block head %}<meta name="robots" content="noindex"><meta name="referrer" content="same-origin">{% endblock %}
{% block content %}
<div class="opening">
  <h1>{{ loan.tool }}: {{ loan.get_status_display|lower }}</h1>
  <p class="intro">Keep the address of this page. It shows our answer.</p>
</div>
{% endblock %}
```

```diff
--- a/config/urls.py
+++ b/config/urls.py
@@ -1,5 +1,7 @@
 from django.contrib import admin
+from django.urls import path

 from frontroom.urls import site_patterns
+from website import views

 admin.site.site_header = admin.site.site_title = "Borrow a Drill"
@@ -8,4 +10,6 @@ urlpatterns = [
     # Pages of your own, such as the one of a single record. Wagtail answers everything that's
     # left, so they come first.
+    path("tools/<slug:slug>/", views.tool, name="tool"),
+    path("loans/<str:code>/", views.loan, name="loan"),
     *site_patterns(admin.site),
 ]
```

Tools have a page now, so staff can get a link to it:

```diff
--- a/tools/admin.py
+++ b/tools/admin.py
@@ -17,5 +17,5 @@ class ToolAdmin(admin.ModelAdmin):

     def view_on_site(self, tool):
-        return None  # Its page on the website comes in step 4.
+        return tool.get_absolute_url() if tool.is_listed else None


```

Wagtail notes the new block in a migration:

```sh
python manage.py makemigrations website
python manage.py migrate
python manage.py check
```

```text
System check identified no issues (0 silenced).
```

**You should see** *Tile cutter* and *Here now* at <http://localhost:8000/tools/tile-cutter/>. The first page of the site is
still the same: whether the list goes there is up to an editor, and that's the next step.

## 5. Publish the page, and ask for a tool

**As an editor.** Log in at <http://localhost:8000/cms/> as `admin`:

1. Press *Pages* at the side, then the pencil beside *Borrow a Drill*.
2. Under *Body*, press the plus sign below the text, and choose *Tools*. Give it a heading, such as *Find a tool*.
3. Press the arrow beside *Save draft*, then *Publish*.

`writer` can do the same up to *Save draft*. In Wagtail, publishing is a permission of its own.

**As a visitor.** Open <http://localhost:8000/> in a private window, so that you aren't logged in:

1. Search for `tile`. **You should see** only the tile cutter, and `?q=tile` in the address.
2. Under *Borrow one*, choose *Tile cutter*, enter the name Gita Rao and the email `gita@example.com`, and press *Ask for it*.

**You should see** a page of your own, with *Tile cutter: asked for*. Leave it open.

## 6. Lend it, and look again

**As staff.** Log in at <http://localhost:8000/data/> as `lender`. Gita Rao is under *To answer*. Open the request and press
*Lend*. **You should see** *Tile cutter for Gita Rao: Lent*, and the button *It’s back* in the place of the other two.

![The request of Gita Rao in Backroom, with the status Lent and the button It's back](https://raw.githubusercontent.com/vvangelovski/frontroom/main/docs/images/tutorial-staff.webp)

**As the visitor.** Load both pages again:

- The page of the request says *Tile cutter: lent*.
- The first page says *Lent at the moment* at the tile cutter.

![Four tools with a search above them, two of them lent, and a form to borrow one](https://raw.githubusercontent.com/vvangelovski/frontroom/main/docs/images/tutorial-website.webp)

The website and the admin show the same records, so there's nothing to copy from one to the other.

## 7. See it say no

**A mistake in the form.** As the visitor, ask for the wallpaper steamer with the email `gita@example`. The browser lets that
pass, and Django doesn't. **You should see** *Enter a valid email address.* at the field, and the name still filled in. Nothing
was saved.

**A tool that's lent.** The extension ladder is with Sam Okafor. Ask for it as the visitor, then press *Lend* at that request as
`lender`. **You should see** *Extension ladder is lent already.*, and the request still says *Asked for*. That's the
constraint from step 2.

**What has to stay private.** As the visitor, look for the broken sander. It's not in the list, not in the form, and
<http://localhost:8000/tools/broken-sander/> says that there's no such page. As `lender`, you see it in Backroom.

**Now as tests**, so that it stays that way. They begin with an empty database, so the command that makes the pages
needs the block too:

```diff
--- a/website/management/commands/seed_website.py
+++ b/website/management/commands/seed_website.py
@@ -21,5 +21,5 @@ class Command(BaseCommand):
                 slug="home",
                 intro="Say here what people can do on this site.",
-                body=[("text", "<p>The first part of the first page.</p>")],
+                body=[("tools", {"heading": "Find a tool"})],
             ),
         )
```

`GeneralChecks` follows every link on the website and opens every admin page as each person. It fails if one of the texts in
`hidden` shows up for a visitor. The other tests are the lines under "Must hold" and "Must never show":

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

    def test_what_was_typed_stays_after_a_mistake(self):
        page = self.ask(Tool.objects.get(slug="tile-cutter"), email="gita@example")
        self.assertContains(page, "Enter a valid email address.", status_code=422)
        self.assertContains(page, 'value="Gita Rao"', status_code=422)
        self.assertFalse(Loan.objects.filter(name="Gita Rao").exists())

    def test_a_tool_that_is_not_listed(self):
        tool = Tool.objects.get(slug="broken-sander")
        self.assertEqual(self.ask(tool).status_code, 422)
        self.assertEqual(self.client.get(tool.get_absolute_url()).status_code, 404)

    def test_programs_that_fill_in_everything(self):
        tool = Tool.objects.get(slug="tile-cutter")
        self.assertEqual(self.ask(tool, leave_empty="x").status_code, 422)
```

```sh
python manage.py test website
```

The last line should be `OK`.

## Where to go next

- **Start again** with an empty database: stop the server, delete `db.sqlite3` and `media`, then run `migrate`, `seed_tools` and
  `seed_website`.
- **Change the look**: the variables at the top of `website/static/website/site.css`, and `ACCENT` and `SIDEBAR_COLOR` in the
  settings for the admin.
- **Keep the page up to date** while somebody fills in the form: [live parts](https://github.com/vvangelovski/frontroom/blob/main/docs/live.md).
- **More with blocks**: [layouts, several searches, pages and maps](https://github.com/vvangelovski/frontroom/blob/main/docs/blocks.md).
- **How the parts fit together**, and which package does what: [how it works](https://github.com/vvangelovski/frontroom/blob/main/docs/how-it-works.md).
- **Put it online**: [on a server](https://github.com/vvangelovski/frontroom/blob/main/docs/deployment.md). The settings and passwords here are for your own computer only.

## If something goes wrong

| You see | What to do |
| --- | --- |
| `No matching distribution found for frontroom` | Your Python is older than 3.12. `python --version` shows it. Make the environment with a newer one |
| `ModuleNotFoundError: No module named 'django'` | The environment isn't active in this terminal. Run the line with `activate` again |
| `Error: That port is already in use.` | Something else runs at 8000. Use `python manage.py runserver 8010`, and 8010 in the addresses here |
| `no such table: tools_tool` | The database doesn't know your models yet: `makemigrations tools`, then `migrate` |
| `There are pages already.` or `There are tools already.` | The command ran before. That's fine, or start again as above |
| `frontroom.E002` | `DataPageMixin` is missing or isn't first: `class ContentPage(DataPageMixin, Page)` |
| `'wagtailsites' is not a registered namespace` | `"wagtail.sites"` is missing in `INSTALLED_APPS`: the first change in step 3 |
| A change with `-` and `+` doesn't fit | Compare the file with the lines without a sign. They show where the change goes |

[All checks and what they mean](https://github.com/vvangelovski/frontroom/blob/main/docs/checks.md).
