# frontroom

**Websites where visitors look things up or send something in, and staff look after the records behind them.**

[Wagtail](https://wagtail.org/) has the pages, and [Django Backroom](https://github.com/vvangelovski/django-backroom)
has the data. Frontroom puts the two in one site: blocks that show your own models on a Wagtail page,
forms for visitors, one login, and an admin for the data that looks like the one for the pages.

> **This is early.** Names and settings will change, it isn't on PyPI yet, and we know of no site that
> runs on it in public. Try it, and pin the commit you try.

## See it in five minutes

A restaurant on your own computer, in two browser windows: a guest orders in one, and the kitchen gets it in the other.
It takes Python 3.12 or later, and nothing else:

```sh
pip install "frontroom[demo] @ git+https://github.com/vvangelovski/frontroom"
frontroom demo restaurant
```

It prints both addresses and what to do there. All of it is made up, in a temporary folder that's gone when you press
Ctrl+C, and it leaves your databases alone. [More about the restaurant](examples/restaurant/README.md).

## Where to begin

| You have | Begin with | What it takes |
| --- | --- | --- |
| **A Wagtail site** | [One block](docs/existing-site.md) that shows your records and takes a form | Two apps, a mixin on one page model, and a rule in your styles. Templates, addresses and your function that saves stay. The step with Backroom can wait |
| **A Wagtail or Django site whose staff need a better admin** | [Backroom at the address of Django's admin](docs/existing-site.md#only-backroom-for-your-staff) | One line in `urls.py`. Your `admin.py` and the permissions in it stay. You may not need Frontroom at all |
| **Nothing yet** | [`frontroom new`](#start-a-site) with made-up data | A new folder. Later, [what to do before it goes public](docs/checks.md#with---deploy) and [a server](#on-a-server-of-your-own) |

After each, `python manage.py check` [says what's missing](docs/checks.md). Taking it out again is [a job of its own](docs/existing-site.md#take-it-out-again):
if editors have used the block, its content goes first. Deleting the code alone loses it.

## Pictures

| What visitors see | The page, in Wagtail | The records, in Backroom |
| --- | --- | --- |
| [![Holiday homes with a search for free nights](docs/images/rentals-website.webp)](docs/images/rentals-website.webp) | [![The same page in Wagtail's editor](docs/images/rentals-pages.webp)](docs/images/rentals-pages.webp) | [![The list of bookings, with a button to confirm a request](docs/images/rentals-data.webp)](docs/images/rentals-data.webp) |

## Start a site

It needs Python 3.12 or later.

```sh
pip install "frontroom @ git+https://github.com/vvangelovski/frontroom"
frontroom new mends --name "Town Mends" --data places --data-label "Places"
```

That makes a folder with a working site, and prints the commands that run it. `places` is the app for your
models, still empty. Begin with `SPEC.md`, one page of questions: who may do what, what has to hold when
two people press at once, and what strangers may never see. Each answer becomes a test.

## Records on a page

A block says which records to show, how to filter them, and which form visitors can send:

```python
class PlacesBlock(DataBlock):
    heading = blocks.CharBlock(default="Places")

    def get_records(self, value, request):
        return Place.objects.filter(status="published")

    def filter_records(self, records, filters):
        return records.filter(name__icontains=filters["q"])

    class Meta:
        template = "website/blocks/places.html"
        filter_class = PlaceFilter  # An ordinary form.
        form_class = PlaceForm  # What strangers can send.
```

Editors put it on any page, also twice, and inside your own layouts. Staff work on the records with an
ordinary `ModelAdmin`. [The guide to data blocks](docs/blocks.md) has layouts, several searches on a page, and
forms with rules of their own. [Live parts beside a form](docs/live.md) shows the last place going while somebody
types, without losing what they typed.

## What's in it

| Part | What it does |
| --- | --- |
| [`datablocks`](src/frontroom/datablocks.py) | `DataBlock` and `DataPageMixin`: records, filters and forms on a Wagtail page |
| [`forms`](src/frontroom/forms.py) | `PublicFormMixin` for forms that strangers send, with a trap for programs, and a limit for each address |
| [`urls`](src/frontroom/urls.py) | Pages at `/cms/`, data at `/data/`, and one login that takes each person to what they may use |
| [Theme](src/frontroom/static/frontroom/backroom-theme.css) | Backroom in colours and type close to Wagtail's, light or dark as chosen there |
| [`admin`](src/frontroom/admin.py) | `OwnedAdmin`, for people who may only see what's theirs. [What it limits and what it doesn't](docs/owners.md) |
| [Live parts](src/frontroom/static/frontroom/live.js) and [maps](src/frontroom/templates/frontroom/map.html) | [Parts of a page that update by themselves](docs/live.md), and places on a map with Leaflet |
| [`seeding`](src/frontroom/seeding.py) | Helpers for commands that fill a site with made-up data and accounts |
| [`testing`](src/frontroom/testing.py) | Checks for every site: who gets in where, every link and admin page, labels, and texts that may not leak |
| [`middleware`](src/frontroom/middleware.py) | Off until you turn it on: [two addresses that say how the site is, and a number for each request in the log](docs/health.md) |
| [Checks](docs/checks.md) | `manage.py check` finds what's missing or in the way, and `check --deploy` what isn't ready for the public |

The settings are in [`conf.py`](src/frontroom/conf.py). [What you can build on](docs/compatibility.md) says which of all
this is meant for your code, which is still an experiment, and which is ours.

## In a Wagtail site that you have

[This guide](docs/existing-site.md) adds one block with a form to a site that's running. Its addresses, its templates and
its login stay as they are, and the guide ends with the way back out. `frontroom new` is only for new sites.

## Examples

Six complete sites, with made-up data and tests. The README of each says how to run it.

| Site | Shows |
| --- | --- |
| [Directory](examples/directory) | Search and a map, a long list in pages, entries that strangers send and editors publish, owners who change only their own |
| [Event](examples/event) | A timetable that updates by itself, and tickets where the last one is sold once |
| [Rentals](examples/rentals) | Search by days, a calendar of free nights, and bookings that can't overlap |
| [Restaurant](examples/restaurant) | A chain with a QR code on each table: orders from the table or for pickup, calling a waiter, a kitchen screen that updates by itself, and staff who see only their own restaurant |
| [Salon](examples/salon) | Appointments by the quarter hour, where nobody is booked twice, moving and cancelling, reminders, and a day view that updates by itself |
| [Shop](examples/shop) | Hot sauce in small batches: limited stock, orders in advance, a basket, Stripe, shipping by weight, and labels made from the recipe |

| The event's website | Its sessions in Backroom |
| --- | --- |
| [![A timetable with two rooms side by side](docs/images/event-website.webp)](docs/images/event-website.webp) | [![The sessions, with a notice for each that can be changed in the list](docs/images/event-data.webp)](docs/images/event-data.webp) |

| The restaurant on a guest's phone | Its kitchen |
| --- | --- |
| [![The menu of a table, what was chosen, and an order whose pepper turns red when it's ready](docs/images/restaurant-website.webp)](docs/images/restaurant-website.webp) | [![Orders in the kitchen by how far they are, with a button to move each on](docs/images/restaurant-kitchen.webp)](docs/images/restaurant-kitchen.webp) |

| The salon's website | Its day in Backroom |
| --- | --- |
| [![The free quarter hours of the day, drawn as the teeth of a comb](docs/images/salon-website.webp)](docs/images/salon-website.webp) | [![The bookings of each stylist side by side, with a button for who has arrived](docs/images/salon-data.webp)](docs/images/salon-data.webp) |

| The shop's website | Its orders and batches in Backroom |
| --- | --- |
| [![Seven bottles on a shelf, each as full as what's left of its batch](docs/images/shop-website.webp)](docs/images/shop-website.webp) | [![What to pack today, and how many bottles each batch has left](docs/images/shop-data.webp)](docs/images/shop-data.webp) |

## With a coding agent

The package brings a skill for Claude Code, Codex, Cursor and the like: the order to build in, a small site
from beginning to end, patterns for the hard parts, and mistakes to avoid. Install the package, then say what
you need:

> We lend tools to our neighbours. They look for one on the website and ask for it. Two of us say yes or
> no. Build it with frontroom. First read `frontroom/.agents/skills/frontroom/SKILL.md` in the installed
> package.

The code in its [walkthrough](src/frontroom/.agents/skills/frontroom/references/walkthrough.md) is run by our
tests, so it's a tutorial for people too.

## On a server of your own

A second skill, [`frontroom-deploy`](src/frontroom/.agents/skills/frontroom-deploy/SKILL.md), puts a site on
one server with Ubuntu, such as at Hetzner, with Docker or Podman: PostgreSQL, https, email, nightly backups
that are tried every week, and the release before if a new one doesn't start. It shows what that costs a month,
and is told to ask before anything that costs money.

Without an agent, `python src/frontroom/.agents/skills/frontroom-deploy/scripts/add_deploy.py SITE` adds the
files, and [their README](src/frontroom/.agents/skills/frontroom-deploy/assets/deploy/README.md) has the steps.

> **Tried in virtual machines only**, not yet on a rented server. [What was tried and what
> wasn't](src/frontroom/.agents/skills/frontroom-deploy/references/tried.md).

## What it doesn't do

- No payments, no email and no accounts for visitors. Add what you need.
- The website's templates are in English. Override them for another language.
- In a new site, Wagtail's admin is at `/cms/` and Backroom at `/data/`, with no setting for others. A site that
  you have [keeps its own addresses](docs/existing-site.md#which-addresses-it-takes), but not one login for both.
- A new site has settings for your own computer. Its README lists what to change before it goes public,
  and `frontroom-deploy` does much of it.

| | Works with | Tested for each change | Tried by hand |
| --- | --- | --- | --- |
| Python | 3.12 and later | 3.12, 3.13 | |
| Django | 5.2, 6.0, 6.1 | 5.2, 6.1 | 6.0 |
| Wagtail | 8.1 | 8.1 | |
| Backroom | 0.1.0b9 | 0.1.0b9 | |
| Database | SQLite, PostgreSQL | SQLite, PostgreSQL 16 | PostgreSQL 18 |
| Browser | Chromium, Firefox, WebKit | Chromium, and a short round in Firefox and WebKit | Nobody tried Safari itself, or a phone |

Only the newest commit gets corrections. Names can change from one to the next, and [the changelog](CHANGELOG.md) says which did.

Found a security hole? [Report it privately](SECURITY.md), not in an issue.

## Work on it

```sh
pip install tox
tox -e django61,lint
tox -e postgres   # Needs the programs of PostgreSQL, such as from "apt install postgresql". Makes its own server
tox -e browser    # Needs a browser: playwright install chromium, or CHROMIUM=/path/to/it
E2E_BROWSER=firefox tox -e browser    # A short round. Also with webkit, after playwright install --with-deps webkit
```

With `E2E_TRACES=traces`, a browser test that fails leaves a recording there, for `playwright show-trace`.

[The lab](lab/README.md) has what takes longer: many people at once, and drills for a server that fails.

Frontroom is under the [MIT license](LICENSE). What comes with it from others keeps its own:

- [Leaflet](src/frontroom/static/frontroom/vendor/leaflet/LICENSE), for the maps: BSD-2-Clause.
- In the restaurant that `frontroom demo` runs, [Turbo](examples/restaurant/live/static/live/vendor/turbo.LICENSE): MIT, with
  [Idiomorph](examples/restaurant/live/static/live/vendor/idiomorph.LICENSE) inside it: 0BSD.
- Its typefaces, [Yanone Kaffeesatz](examples/restaurant/website/static/website/fonts/yanone-kaffeesatz.OFL.txt) and
  [Commissioner](examples/restaurant/website/static/website/fonts/commissioner.OFL.txt): SIL Open Font License 1.1.

A site made with `frontroom new` has none of the restaurant's files.
