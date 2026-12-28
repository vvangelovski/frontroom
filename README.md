<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img alt="Frontroom" src="docs/images/logo.svg" width="284" height="70">
  </picture>
</h1>

**Build searchable listings, booking forms and live availability pages with Django and Wagtail.**

Frontroom lets editors place data from your Django models on [Wagtail](https://wagtail.org/) pages. Visitors can
search records and submit forms. Staff manage the records through
[Django Backroom](https://github.com/vvangelovski/django-backroom), while your application handles permissions and
business rules.

> **This is a beta.** Names and settings can still change, and we know of no site that runs on it in public. Pin the
> version you try. [Compatibility and limitations](#compatibility-and-limitations) says what was tested and what wasn't.

## Try the restaurant

Open the guest menu and kitchen dashboard side by side. Place an order as a guest and watch it appear in the kitchen.
You need Python 3.12 or later, a [fresh virtual environment](https://docs.python.org/3/library/venv.html) and a browser:

```sh
python -m pip install "frontroom[demo]"
frontroom demo restaurant
```

[![A guest's phone says that order 4 is at the kitchen. Beside it, the kitchen has a ticket for order 4: table 4, one coffee, and a button to start it](docs/images/restaurant-order.webp)](docs/images/restaurant-order.webp)

*Left, the guest at table 4. Right, the kitchen, a few seconds after the guest ordered a coffee.*

The command prints these addresses:

- **Kitchen** needs a staff login: `mill-manager`, password `example`.
- **Guest** is the menu of table 4, without a login. Open it in a private window, so that it isn't logged in as staff.
- **Website**, **Pages** and **Records** are the public site, Wagtail and Backroom.

Add a coffee as the guest and send it. Within four seconds the kitchen has a ticket. Press *Start*, and the guest's page says
*Being cooked*. All of it is made up and kept in a temporary folder. Ctrl+C stops the site and deletes that folder, and your
own databases are never used.

[The restaurant guide](examples/restaurant) has the setup in detail and more to try, such as a dish that sells out while a
guest is ordering it.

[![The kitchen's screen, with orders to start, orders that are cooking, and a button for each dish that can run out](docs/images/restaurant-kitchen.webp)](docs/images/restaurant-kitchen.webp)

*The whole kitchen screen. Pressing a dish marks it as sold out.*

## What it's good for

Say a course has one place left, and somebody is filling in the form when another visitor takes it. The number
of free places drops to zero by itself, and the text already entered stays. That's a [live part](docs/live.md), and it needs no JavaScript of yours. The
number on the page reserves nothing: your function that saves still checks for a free place when the form is sent.

<a id="start-a-site"></a>

## Choose a starting point

| You have | Start with |
| --- | --- |
| **Nothing yet** | [The tutorial](docs/tutorial.md). You build a small tool library with a search, a form and an admin for staff |
| **A Wagtail site** | [Integrating with an existing Wagtail site](docs/existing-site.md). You add one block with a form. Addresses and logins stay as they are, and the guide ends with how to remove it safely |
| **A Django or Wagtail site whose staff need a better admin** | [Django Backroom alone](docs/existing-site.md#only-backroom-for-your-staff). It's one line in `urls.py`, and your `admin.py` stays. You may not need Frontroom at all |

For a new project without the tutorial:

```sh
python -m pip install frontroom
frontroom new mends --name "Town Mends" --data places --data-label "Places"
```

That makes a folder with a working site and an empty app `places` for your models, and prints the commands that run it.

## How it works

You write a block. It says which records to show, how to search them, and which form visitors can send. This one is from
[the tutorial](docs/tutorial.md), which has the rest of the code:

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

- **It assumes** a model `Tool` with a name and a text `about`. `public()` and `with_lent()` are methods of its own queryset. The two
  forms are ordinary Django forms, and `LoanForm` also has Frontroom's `PublicFormMixin`.
- **The template** is yours, at `website/templates/website/blocks/tools.html`. It gets `records`, `filters` and `form`.
- **To register it**, add `("tools", ToolsBlock())` to the `StreamField` of a page model that has `DataPageMixin` before `Page`.
- **Editors** then add the block to a page in Wagtail and write its heading. **Staff** change the tools and answer requests in
  Backroom, through an ordinary `ModelAdmin`.

[How the parts fit together](docs/how-it-works.md) follows a form from the page to the database, and says which package does what.

## Examples and guides

[![Holiday homes with a search for free nights](docs/images/rentals-website.webp)](docs/images/rentals-website.webp)

*One of [six complete example sites](docs/examples.md): a directory, an event, holiday rentals, a restaurant, a salon and a shop.*

- [All documentation](docs/README.md), by what you want to do
- [Tutorial](docs/tutorial.md): from an empty folder to a working application
- [Blocks, public forms, pagination and maps](docs/blocks.md), and [live parts](docs/live.md)
- [Integrating with an existing Wagtail site](docs/existing-site.md)
- [Public API and settings](docs/compatibility.md), and [system checks](docs/checks.md)
- [Deployment](docs/deployment.md) on a server of your own

**With a coding agent**, such as Claude Code, Codex or Cursor: the package has a skill with the order to build in, patterns and known
mistakes. Install Frontroom, say what you need, and add: *First read `frontroom/.agents/skills/frontroom/SKILL.md` in the installed
package.* [More about both skills](docs/README.md#contribute-or-use-a-coding-agent).

<a id="what-it-doesnt-do"></a>

## Compatibility and limitations

| | Works with | Tested for each change | Tried by hand |
| --- | --- | --- | --- |
| Python | 3.12 and later | 3.12, 3.13 | |
| Django | 5.2, 6.0, 6.1 | 5.2, 6.1 | 6.0 |
| Wagtail | 8.1 | 8.1 | |
| Backroom | 0.1.0b10 and later | 0.1.0b10 | |
| Database | SQLite, PostgreSQL | SQLite, PostgreSQL 16 | PostgreSQL 18 |
| Browser | Chromium, Firefox, WebKit | Chromium, and a short round in Firefox and WebKit | Nobody tried Safari itself, or a phone |

- **Payments, emails to visitors and visitor accounts aren't included.** Two examples show payments with Stripe and reminders by email.
  That code belongs to the examples.
- The website's templates are in English. Override them for another language.
- A new site has Wagtail at `/cms/` and Backroom at `/data/`, with one login. There's no setting for other addresses. An existing site
  keeps its own addresses, and doesn't get that shared login.
- <a id="on-a-server-of-your-own"></a>A new site has settings for your own computer. The files for a server
  [were tried in virtual machines and containers](docs/deployment.md#what-was-tried), not yet on a rented server.
- Only the newest version gets corrections. [What can change](docs/compatibility.md) is listed for each part, and
  [the changelog](CHANGELOG.md) says what did.

Found a security hole? [Report it privately](SECURITY.md), not in an issue.

## Contributing and license

```sh
python -m pip install tox
tox -e django61,lint
```

[CONTRIBUTING.md](CONTRIBUTING.md) has the other tests and what they need.

Frontroom is under the [MIT license](LICENSE). What comes with it from others keeps its own:

- [Leaflet](src/frontroom/static/frontroom/vendor/leaflet/LICENSE), for the maps: BSD-2-Clause.
- In the restaurant that `frontroom demo` runs, [Turbo](examples/restaurant/live/static/live/vendor/turbo.LICENSE): MIT, with
  [Idiomorph](examples/restaurant/live/static/live/vendor/idiomorph.LICENSE) inside it: 0BSD.
- Its typefaces, [Yanone Kaffeesatz](examples/restaurant/website/static/website/fonts/yanone-kaffeesatz.OFL.txt) and
  [Commissioner](examples/restaurant/website/static/website/fonts/commissioner.OFL.txt): SIL Open Font License 1.1.

A site made with `frontroom new` has none of the restaurant's files.
