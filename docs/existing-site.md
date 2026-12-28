# Integrating with an existing Wagtail site

For developers with a Wagtail site that's running. It takes changes in the settings, `urls.py`, one app of yours, one page model, its template and your styles.
[See that it worked](#see-that-it-worked) has what to look at afterwards.

This adds one block to a Wagtail site that's running: it lists your own records on a page and takes a form, and staff
get Backroom for those records. **Every address stays what it is.** At the end is the way back out, without losing what
editors wrote.

The site here is [a small one](../tests/existing_site) with the layout that `wagtail start` makes: Wagtail's admin at
`/admin/`, Django's at `/django-admin/`, a base template of its own, and an app `talks` with a form that works. Our
tests apply each change on this page to it as it's written. They check that what worked before still does, and then
take it all out again. They do the same with [other sites](../tests/hosts/README.md) that differ from it: a layout
with streams in it, two languages, a user model without `username`, an admin with rules of its own, several sites, two
of these together, and what `wagtail start` makes.

Is there no site yet? Then follow [the tutorial](tutorial.md), and you don't need this page.

## Before you begin

- **Python 3.12 or later, Django 5.2 to 6.1, and Wagtail 8.1.** With an older Wagtail, upgrade that first and by
  itself. Otherwise pip upgrades it together with this.
- `django.contrib.admin` is installed, `APP_DIRS` or its loader is on, and so is the context processor
  `django.template.context_processors.request`. `wagtail start` does all three.
- What you have is right: `python manage.py check` has no errors. [Before you install it](checks.md#before-you-install-it)
  shows how to look at the versions and at what pip would change.
- A copy of the database, and a branch. Try it on your own computer first.
- You know what the page shows today, and who may do what. Write down a few addresses and accounts to look at afterwards.

**In which order.** After each of these you can stop, and go on another day:

1. One block on one page that isn't important (steps 1 and 3 to 7).
2. Backroom for staff (step 2), or not at all. The block doesn't need it.
3. More of it: [your own markup, rules, searches and live numbers](extending.md).

**What often goes wrong:**

| Mistake | What happens |
| --- | --- |
| `get_records` returns all records | Visitors see what isn't public, and can choose it in the form. That method is the only limit |
| Several sites or languages, and `get_records` doesn't ask which one | Each site shows and takes the records of all. Frontroom doesn't keep them apart. [How to](extending.md#several-sites-and-languages) |
| The form saves by itself, and not through your function | The last seat is sold twice |
| `{% block_anchor %}` is missing in a layout | After sending, the browser stays at the top of the page |
| The rule in step 6 is missing | People see a field *Leave this empty*, fill it in, and their form is refused |
| The block is deleted from the code before its content | [What editors wrote is lost](#take-it-out-again) |

## Which addresses it takes

None, the way it's done here. A new site gets its addresses from `site_patterns()` in `frontroom.urls`, and this guide
doesn't use that.

| If you do want `site_patterns()` | Then |
| --- | --- |
| It takes `/cms/`, `/data/`, `/look.css` and `/documents/`, and gives the rest to Wagtail's pages | They're fixed. There's no setting for others |
| You have a page or a view at `/data/`, `/cms/` or `/look.css` | The first one in `urlpatterns` wins, and the other can't be reached any more. Nothing warns you. Keep to this guide |
| Wagtail's admin is at `/admin/` | It moves to `/cms/`. Bookmarks and links in old emails break, unless you redirect them |

What you don't get without it: one page to log in for both admins, Backroom in light or dark as chosen in Wagtail, and
the ready-made tests in `frontroom.testing`, which look at `/cms/` and `/data/`.
People log in where they did before. Someone who may use both admins logs in once, as before.

## Add it

**1. Install it**, and pin the version you try:

```sh
pip install frontroom==0.1.0b2
```

Then two apps, after your own and before Wagtail's:

```diff
--- a/school/settings.py
+++ b/school/settings.py
@@ -13,5 +13,7 @@
     "home",
     "talks",
+    "frontroom",
+    "backroom",
     "wagtail.contrib.forms",
     "wagtail.contrib.redirects",
     "wagtail.embeds",
```

Two things change in Wagtail from this alone. Staff get a link *Data* in its menu, which `FRONTROOM = {"DATA_LABEL":
"Talks"}` in the settings renames. The page to log in shows `WAGTAIL_SITE_NAME` in the place of Wagtail's logo. A
template `wagtailadmin/login.html` in an app of yours still wins.

**2. Backroom at the address that Django's admin has.** Your `admin.py` stays as it is:

```diff
--- a/school/urls.py
+++ b/school/urls.py
@@ -1,3 +1,4 @@
+from backroom import site_urls
 from django.contrib import admin
 from django.urls import include, path
 from wagtail import urls as wagtail_urls
@@ -7,5 +8,5 @@
 from talks import views
 
 urlpatterns = [
-    path("django-admin/", admin.site.urls),
+    path("django-admin/", site_urls(admin.site)),
     path("admin/", include(wagtailadmin_urls)),
     path("documents/", include(wagtaildocs_urls)),
```

You can leave this step out, and do it another day: the block works without it. If your admin has templates or scripts of
its own, read [what to check first](https://django-backroom.readthedocs.io/en/latest/guides/moving-over.html).

**3. The form.** It's the one you have, for strangers. The function that saves stays the only one that says who gets the
last seat:

```diff
--- a/talks/forms.py
+++ b/talks/forms.py
@@ -1,6 +1,9 @@
 from django import forms
+from django.core.exceptions import ValidationError
+from frontroom.forms import PublicFormMixin
 
 from .models import Booking, Talk
+from .services import TalkFull, book
 
 
 class BookingForm(forms.ModelForm):
@@ -11,3 +14,14 @@
     def __init__(self, *args, **kwargs):
         super().__init__(*args, **kwargs)
         self.fields["talk"].queryset = Talk.objects.filter(is_public=True)
+
+
+class PublicBookingForm(PublicFormMixin, BookingForm):
+    """In a block on a page. ``records`` is what that block shows."""
+
+    def save(self):
+        data = self.cleaned_data
+        try:
+            return book(data["talk"], data["name"], data["email"])
+        except TalkFull:
+            raise ValidationError({"talk": "This talk is full."}) from None
```

**4. The block**, and its template:

```diff
--- /dev/null
+++ b/talks/blocks.py
@@ -0,0 +1,17 @@
+from frontroom.datablocks import DataBlock
+from wagtail import blocks
+
+from .forms import PublicBookingForm
+from .models import Talk
+
+
+class TalksBlock(DataBlock):
+    heading = blocks.CharBlock(default="Talks")
+
+    def get_records(self, value, request):
+        """Only what the whole world may see."""
+        return Talk.objects.filter(is_public=True)
+
+    class Meta:
+        template = "talks/blocks/talks.html"
+        form_class = PublicBookingForm
--- /dev/null
+++ b/talks/templates/talks/blocks/talks.html
@@ -0,0 +1,6 @@
+<h2>{{ value.heading }}</h2>
+<ul>
+  {% for talk in records %}<li>{{ talk }}</li>{% empty %}<li>None at the moment.</li>{% endfor %}
+</ul>
+{% if is_sent %}<p role="status">See you there.</p>{% endif %}
+{% if form %}{% include "frontroom/form.html" with button="Book" %}{% endif %}
```

**5. The page** can have the block, and takes its form:

```diff
--- a/home/models.py
+++ b/home/models.py
@@ -1,14 +1,18 @@
+from frontroom.datablocks import DataPageMixin
 from wagtail import blocks
 from wagtail.admin.panels import FieldPanel
 from wagtail.fields import StreamField
 from wagtail.models import Page
 
+from talks.blocks import TalksBlock
 
-class HomePage(Page):
+
+class HomePage(DataPageMixin, Page):
     body = StreamField(
         [
             ("heading", blocks.CharBlock()),
             ("text", blocks.RichTextBlock()),
+            ("talks", TalksBlock()),
         ],
         blank=True,
     )
```

Its template keeps your base. Around the new block goes an element with the id that forms and links lead to:

```diff
--- a/home/templates/home/home_page.html
+++ b/home/templates/home/home_page.html
@@ -1,8 +1,8 @@
 {% extends "base.html" %}
-{% load wagtailcore_tags %}
+{% load wagtailcore_tags frontroom %}
 {% block content %}
 <h1>{{ page.title }}</h1>
 {% for block in page.body %}
-{% if block.block_type == "heading" %}<h2>{{ block.value }}</h2>{% else %}{% include_block block %}{% endif %}
+{% if block.block_type == "heading" %}<h2>{{ block.value }}</h2>{% elif block.block_type == "talks" %}<section id="{% block_anchor block %}">{% include_block block %}</section>{% else %}{% include_block block %}{% endif %}
 {% endfor %}
 {% endblock %}
```

**6. One rule in your styles.** The form has a field that only programs fill in. `frontroom/site.css` hides it, and also
sets the look of a whole site, so take just this:

```diff
--- a/school/static/css/school.css
+++ b/school/static/css/school.css
@@ -1,3 +1,4 @@
 body { max-width: 40rem; margin: 2rem auto; font-family: Georgia, serif; }
 header { padding-bottom: 1rem; border-bottom: 3px double; }
 .errorlist { color: #a00; }
+.field-leave_empty { position: absolute; inset-inline-start: -99rem; }
```

**7. The database.** Backroom has two small tables, and Wagtail notes the new block:

```sh
python manage.py makemigrations home --name talks_block
python manage.py migrate
python manage.py check
```

`check` finds the usual slips, such as the mixin after `Page`: [what it says and what to do](checks.md).

On a server, also run `python manage.py collectstatic`.

## Only Backroom, for your staff

That's step 2 alone, and it needs [Django Backroom](https://django-backroom.readthedocs.io/) without Frontroom:

```sh
pip install django-backroom
```

`"backroom"` above `"django.contrib.admin"` in `INSTALLED_APPS`, the line in `urls.py` from step 2, then `migrate`.

- **Who gets in** stays as it is: *staff status* opens Backroom, and the permission *Can access Wagtail admin* opens Wagtail.
  They're separate, so give people one or both. A group for the data and another for the pages keeps them apart.
- **What they see in it** comes from the permissions of each model, as in Django's admin. For people who may see only their own
  records, Frontroom has [`OwnedAdmin`](owners.md).
- **The menu** is `BACKROOM["SIDEBAR"]` in the settings, and links to Wagtail can be in it. With Frontroom installed too, Wagtail's
  menu has a link back.

## See that it worked

| Do this | What you see |
| --- | --- |
| Open a page that you didn't change | The same as before |
| Log in at `/admin/`, edit the page, add *Talks* to its body and publish | Your talks on the page, and a form |
| Send the form | *See you there.* and the booking at `/django-admin/` |
| Send it for a talk that's full | *This talk is full.* at the field, and what was typed is still there |
| Use the form that you had, at `/talks/` | The same as before |
| Log in as somebody who may only use one of the admins | They get in there, and not in the other |

Next, let the block [keep up to date while somebody types](live.md), or read about
[searches, layouts and forms](blocks.md).

## Take it out again

First say what you mean by it. These are four different things:

| You want | Do this | What's kept |
| --- | --- | --- |
| No form for a while | Return `None` from [`get_form`](blocks.md#what-you-can-override) | The block, its words and the list. Nobody can send anything, also not from a page that's still open |
| The block off one page | An editor deletes it in Wagtail | Older versions of the page have it, and going back brings it back |
| No Backroom, but the block | Put the old line back in `urls.py` | Everything. Django's admin is at the same address again |
| Nothing of Frontroom in the project | Steps 1 to 4 | Pages, drafts, older versions, bookings and permissions. The block becomes text |

For the last one, **don't begin by deleting the block from the code.** Wagtail then shows the page without it and says nothing. The next time
somebody saves that page, what an editor wrote in the block is gone. So the content goes first, then the code. Try it
on a copy of the database, and keep a backup.

**1. Look for it**, also in drafts and in older versions that somebody can go back to:

`find_blocks.py`

```python
from frontroom.datablocks import DataPageMixin
from wagtail.models import get_page_models

for model in get_page_models():
    if not issubclass(model, DataPageMixin):
        continue
    for page in model.objects.all():
        versions = [("now", page)]
        versions += [(f"version {r.pk}", r.as_object()) for r in page.revisions.order_by("pk")]
        for label, version in versions:
            for placed in version.get_data_blocks():
                kind = type(placed.block).__name__
                print(f"{page.pk} {page.url_path} {label}: {kind} {dict(placed.value)}")
```

```sh
python manage.py shell -v0 < find_blocks.py
```

It looks at pages. If you put a data block in a snippet or a setting as well, look there yourself.

**2. Turn it into something that stays**, while the block is still in the code. Here the heading becomes text with a link
to the form that you had. This changes the page, its drafts and its old versions:

`home/migrations/0003_talks_to_text.py`

```python
from django.db import migrations
from django.utils.html import escape
from wagtail.blocks.migrations.migrate_operation import MigrateStreamData
from wagtail.blocks.migrations.operations import BaseBlockOperation


class TalksToText(BaseBlockOperation):
    operation_name_fragment = "talks_to_text"

    def apply(self, block_value):
        return [self.change(child) if child["type"] == "talks" else child for child in block_value]

    def change(self, child):
        heading = escape(child["value"]["heading"])
        text = f'<h2>{heading}</h2><p><a href="/talks/">Book a talk</a></p>'
        return {**child, "type": "text", "value": text}


class Migration(migrations.Migration):
    dependencies = [("home", "0002_talks_block")]

    operations = [
        # The empty path is the stream itself. A block in a layout needs the path to that.
        MigrateStreamData("home", "HomePage", "body", [(TalksToText(), "")]),
    ]
```

**A block in a layout needs a line of its own.** The path is the way to the stream that the block is in, such as
`(TalksToText(), "columns.left")` and `(TalksToText(), "columns.right")` for a layout `columns` with two streams, beside the one with `""`.
Without that line the block stays, and step 1 still finds it.

It can't be undone, except from the backup. Run `migrate` and then step 1 again: it finds nothing. Editors shouldn't save
pages between these steps, or it may come back from a page that was open.

**3. Take out the code** that steps 3 to 6 put in. Then:

```sh
python manage.py makemigrations home --name without_talks_block
python manage.py migrate
```

The migrations stay. They need Wagtail, and nothing of ours.

If your `admin.py` uses `OwnedAdmin`, **write its rules yourself before you take it out**. Without them everybody with the permission
sees and changes the records of everybody. It's a `get_queryset` and a `formfield_for_foreignkey`:
[the same admin without it](../tests/hosts/members/host/talks/admin.py), and [with it](../tests/hosts/members/staff/talks/admin.py). Log in
as somebody who owns one record, and look.

**4. Take out Backroom.** Put the old line back in `urls.py`. Then drop its two tables while it's still installed, take
both apps out of the settings, and uninstall:

```sh
python manage.py migrate backroom zero
pip uninstall frontroom django-backroom
```

Bookings that came through the block are ordinary records of yours, and stay.

Two rows are left in Django's table of content types, without permissions. `python manage.py remove_stale_contenttypes --include-stale-apps`
shows them, and asks before it deletes them. It also finds those of other apps that you took out earlier, so read the list.

## If the code is gone already

Don't save any page, and put the block back into the code. As long as nobody saved, everything is still in the database.

There's also a way without a conversion: a block of your own, with the same name in the stream and the same fields.
It shows the words of the old one, on pages, in drafts and in older versions, and it needs nothing of ours:

`home/models.py`

```python
class OldTalksBlock(blocks.StructBlock):
    """For what editors wrote while Frontroom was here, also in old versions."""

    heading = blocks.CharBlock()

    class Meta:
        template = "home/blocks/old_talks.html"
        label = "Talks (old)"
```

Then `("talks", OldTalksBlock())` in the stream. [The whole example](../tests/hosts/plain/keep/home). What was saved in the meantime
doesn't come back by itself. Older versions of the page still have it, and going back to one works again with this block.
