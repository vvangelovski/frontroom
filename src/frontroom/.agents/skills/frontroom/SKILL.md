---
name: frontroom
description: Use when someone wants a new website where people look things up or send something in, and staff look after the records behind it - a directory, listings, courses, an event with tickets, rentals, bookings, a club or a library - built with Django, Wagtail and django-backroom, by way of the package frontroom. Also use to add a block, a public form or a role to a site made this way, or when Wagtail and Backroom misbehave side by side (login goes in circles, "Multiple instances of the modelsearch app").
---

# Websites with Wagtail for the pages and Backroom for the data

The website shows two kinds of things. **Pages** are written by hand, one by one, and live in Wagtail at
`/cms/`. **Records** come in rows, have statuses and rules, and live in ordinary Django models with
Backroom at `/data/`. A block on a Wagtail page shows records and takes a form. One login serves both.

When unsure where something belongs: if there will be twenty alike, or a computer changes it, it's a
record.

## When not to

- Only pages, no records: Wagtail alone. Only staff, no website: Backroom alone.
- A shop with a basket and payments, or members who talk to each other: start from a package for that.
- An existing Wagtail site: `frontroom new` makes new ones only. See "In a site that exists" below.

## Steps

Paths are from this skill's folder. Do them in this order.

0. **Install.** Python 3.12 or later. `pip install frontroom`. Somebody who wants to see what comes out
   first can run a finished site: `frontroom demo restaurant`. It's made up, and touches no database of theirs.
1. **Spec.** Fill in a copy of `../../../site_template/SPEC.md` with what the person said. Ask only about what you
   can't undo later or can't guess: who may do what, what strangers may never see. Guess the rest and
   say so in the spec.
2. **Make the site.** `frontroom new FOLDER --name "..." --data APP --data-label "..."
   --time-zone Area/City`. `--copy-app PATH` takes over an app that exists. Save the spec as its `SPEC.md`.
   Then `python -m venv .venv` and `pip install -r requirements.txt` there.
3. **Records first**: models, `admin.py`, the dashboard, the command that seeds them. Follow
   `references/walkthrough.md`, one small site complete, with what to see after each step. Backroom's own skill has everything about the
   admin: `backroom/.agents/skills/django-backroom/SKILL.md` in the installed package.
4. **Website**: a block for each list, a form for what strangers send, a view for the page of one
   record. `references/patterns.md` has search, maps, owners, limited places, bookings, calendars and
   parts that update by themselves.
5. **Look**: `website/static/website/site.css` sets the variables from the top of the package's
   `static/frontroom/site.css`. Choose a colour,
   a typeface and a first page that fit this subject. Change `logo.svg`, `mark.svg` and `icon.svg`.
   For Backroom, `ACCENT` and `SIDEBAR_COLOR` in the settings: the logo is on that sidebar.
6. **Tests**: every line under "Must hold" and "Must never show" in the spec is a test. Give `Checks` the
   roles, and in `hidden` texts from the seeds that strangers may not see.
7. **Check**, all of it, before saying it's done:

   ```sh
   python manage.py check && python manage.py makemigrations --check    # frontroom.E… and W… : docs/checks.md
   python manage.py test website
   python manage.py runserver &    # after migrate and the seeds
   python SKILL/scripts/check_browser.py http://localhost:8000 --log-in admin --admin /data/APP/MODEL/
   ```

   Then look at the pictures in `checks/` yourself, phone ones too. The script finds what's broken, not
   what's ugly or wrong.
8. **Hand over**: update the README (accounts, seeds, what's not in), and say which points of "Before it
   goes public" are open. To put it on a server, go on with `../frontroom-deploy/SKILL.md`.

## In a site that exists

Follow <https://github.com/vvangelovski/frontroom/blob/main/docs/existing-site.md>, every change of which is tested. In
short, and in this order:

1. **Look first**: the versions (Wagtail 8.1, or that upgrade comes first and alone), the addresses in `urls.py`, the
   base template, and the forms and functions that save. Run the site's tests, and write down what has to stay.
2. `frontroom` and `backroom` in `INSTALLED_APPS`, after the site's own apps and above the ones from Wagtail.
3. **Keep the addresses.** Only the line of Django's admin changes, from `admin.site.urls` to `site_urls(admin.site)`
   from `backroom`. Don't use `site_patterns()` there: it moves Wagtail's admin to `/cms/`, and takes `/data/` and
   `/look.css` from whatever has them. If they want that all the same, say what breaks before you do it.
4. `DataPageMixin` before `Page` on the page model with data blocks. A template of your own needs an element with
   `id="{% block_anchor block %}"` around each.
5. Without `frontroom/site.css`, copy its rule for `.field-leave_empty`. Otherwise people see the trap for programs.
6. **Taking it out**: the content of the blocks first, then the code. Wagtail shows a page without a block that it doesn't
   know, and deletes it when somebody saves. The guide has the script and the migration.

## Rules that keep the sites alike

- Don't edit the installed package or copy it into the site. To change something for one site, override a
  template block or a CSS variable, or put the code in `website/`.
- One method, such as `Tool.objects.public()`, says what strangers may see. Lists, single pages, forms
  and maps all use it.
- Public forms name their fields one by one and use `PublicFormMixin`. Status, price and owner are set by
  code.
- A status changes by a button in Backroom (`object_actions`) with a permission, never through the form.
- A limit ("the last ticket") is checked again inside a transaction with a lock, or by a constraint in
  the database. The check in the form is only for a friendly message.
- Pages of one request have an address nobody can guess: a random code or a signed number.
- Say on the site only what really happens. No "we'll email you" without an email.
- Seeds use made-up people and `example.com`, and refuse to run without `DEBUG`.

## When something is odd

Read `references/pitfalls.md`. It has the mistakes made on earlier sites, by symptom.
