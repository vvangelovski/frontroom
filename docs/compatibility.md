# Public API and compatibility

For developers who want to know which names they can use, and what an upgrade may change.

Frontroom is a beta. **Any name here can still change from one version to the next**, and only the newest version gets
corrections. So pin the version you use, and read [the changelog](../CHANGELOG.md) before you take a newer one. There's no
date for a final 0.1.0, and no promise of long support.

What this page adds is what kind of change to expect:

| | What it means |
| --- | --- |
| **Supported** | Meant for your code, described in a guide, and used by our tests. If it changes, the changelog says so and what to do |
| **Experimental** | Use it, and expect to change your code. The changelog says so when it changes |
| **Private** | Not for your code. It changes without a word |

What isn't on this page is private.

## Data blocks

| | What | Guide |
| --- | --- | --- |
| Supported | `frontroom.datablocks.DataBlock` with `get_records`, `filter_records`, `get_form` and `get_context`, and in its `Meta`: `template`, `filter_class`, `form_class` | [Blocks](blocks.md) |
| Supported | `frontroom.datablocks.DataPageMixin`, first in the bases of your page, with `accepts_block` and `get_data_blocks` | [Blocks](blocks.md#in-a-layout) |
| Supported | In the template: `records`, `form`, `filters`, `block_id`, `is_sent` and `live` | [Blocks](blocks.md) |
| Experimental | `find_data_block`, and on what it returns `id`, `block`, `value` and `parents` | [Blocks](blocks.md#what-you-can-override) |
| Private | The module `frontroom.queries`, everything else in `frontroom.datablocks`, and what they put on the request | |

**The state of a block is in the address**, and nowhere else: `?q=…` for one search, `?ID-q=…` where two could be meant,
and `?sent=ID` after a form. Links that people saved keep working as long as the block has its id. Make such an address with
`{% query %}`, not by hand. [What the id is](blocks.md#in-a-layout), and which blocks have none that lasts.

A page number is one more field of your `filter_class`. Frontroom has no pages of its own:
[Pagination](blocks.md#pagination) shows how it's done.

## Forms

| | What | Guide |
| --- | --- | --- |
| Supported | `frontroom.forms.PublicFormMixin` with `records`, your `save()`, and `get_success_url(saved)` | [Custom form handling](blocks.md#custom-form-handling) |
| Supported | A `ValidationError` from `save()` is an error in the form: status 422, and what was typed is still there. Any other exception goes on | The same |
| Supported | 20 forms from one address in ten minutes | [W101](checks.md#w101) |
| Experimental | `frontroom.forms.too_many`, for a view of your own. Its limits, and how it counts | |
| Private | The names of its keys in the cache. The field `leave_empty`, but for [the rule that hides it](existing-site.md#add-it) | |

Frontroom opens no transaction around `save()`. Who gets the last place is up to your function.

A few sentences in forms are [in English only](extending.md#words-that-stay-english).

## Templates

| | What |
| --- | --- |
| Supported | `{% load frontroom %}` with `{% block_anchor %}` and `{% query %}` |
| Supported | To include: `frontroom/form.html` with `form`, `block_id`, `button` and `title`, and `frontroom/fields.html` with `form`. If you write the fields yourself, `filters.kept_searches` |
| Supported | To extend: `frontroom/base.html` and `frontroom/page.html`, with the blocks `title`, `head`, `body_class`, `brand`, `menu`, `content` and `footer` |
| Experimental | `frontroom/map.html` with `places` and `map_id`. `{% site_name %}`, `{% frontroom_setting %}` and `{% map_tiles %}`. [Maps](blocks.md#maps) |
| Experimental | The variables at the top of `frontroom/site.css`, and `frontroom/backroom-theme.css` |
| Private | The markup and the classes inside these templates. A copy of one in your site stays as it was when ours changes |

## Live parts

| | What | Guide |
| --- | --- | --- |
| Supported | `live` in the `Meta` of a block, and `data-live="SECONDS"` on an element whose `id` is on the page once, with `frontroom/live.js` | [Live parts](live.md) |
| Supported | What somebody types or has the focus in is left alone. Old numbers get a note, and it goes when there's an answer | [What the script does](live.md#what-the-script-does) |
| Experimental | The class `live-note`, and the words in it, which are English | |
| Private | Everything else in the script. There are no events and no functions to call | |

The restaurant's pages keep up in a way of their own, with Turbo. That code is the example's.

## Something of their own

| | What | Guide |
| --- | --- | --- |
| Experimental | `frontroom.private.PrivateDataBlock` with `get_own` and `get_sample`, and `is_sample` in the template | [Self-service](self-service.md) |
| Experimental | `frontroom.private.PrivatePageMixin`, in the place of `DataPageMixin` | The same |

Private links, what people can do and the history of a record are code of the salon example. They're not part of the package.

## Addresses, middleware and settings

| | What | Guide |
| --- | --- | --- |
| Supported | `frontroom.middleware.health` with `/livez` and `/readyz`, `frontroom.middleware.request_id` with `X-Request-ID`, and `frontroom.middleware.RequestId` for the log | [Health](health.md) |
| Supported | The settings in `FRONTROOM` | [Settings](#settings) |
| Supported | The ids of the checks, such as `frontroom.W102`, so that silencing one lasts | [Checks](checks.md) |
| Experimental | `frontroom.urls.site_patterns`, for new sites. Its addresses are fixed | [Which addresses it takes](existing-site.md#which-addresses-it-takes) |
| Private | `/healthz`, an older name of `/readyz`. `frontroom.views` | |

## Settings

All are keys of one setting, `FRONTROOM`, and all are optional:

| Key | Without it | What it does |
| --- | --- | --- |
| `DATA_LABEL` | `"Data"` | The name of the link to Backroom in Wagtail's menu |
| `STYLES` | `[]` | Static files that `frontroom/base.html` loads after `frontroom/site.css` |
| `ICON` | `""` | A static file, for the tab of the browser |
| `MARK` | `""` | A static file, for the top of Wagtail's sidebar. It's on a dark colour |
| `TILES` | OpenStreetMap | The address of the map's pictures, with `{z}`, `{x}` and `{y}` |
| `TILES_CREDIT` | OpenStreetMap's | Who made the map, as HTML. It's shown on the map |
| `READY_NEEDS` | `["database", "cache"]` | What [`/readyz`](health.md#is-it-there-and-can-it-work) asks |
| `READY_SECONDS` | `2` | How long it waits for each |

```python
FRONTROOM = {
    "DATA_LABEL": "Tools",
    "STYLES": ["website/site.css"],
}
```

Backroom has [a setting of its own](https://django-backroom.readthedocs.io/), `BACKROOM`.

## Staff, tests and seeds

| | What | Guide |
| --- | --- | --- |
| Supported | `frontroom.admin.OwnedAdmin` with `owner_path`, `sees_all` and `may_see_all`, for what its table says and nothing else | [Owners](owners.md) |
| Experimental | `frontroom.testing.GeneralChecks` and `frontroom.testing.SiteChecks`. They look for `/cms/` and `/data/`, and new checks can fail in your site | |
| Experimental | `frontroom.seeding`, for made-up data only: its accounts have a password that everyone knows | |
| Private | `frontroom.browsers`, `frontroom.demos` | |

## Commands

| | What |
| --- | --- |
| Experimental | `frontroom new`. What it made is yours: a newer Frontroom doesn't change it |
| Experimental | `frontroom demo restaurant`. For a look, never for a site that others use |
| Experimental | The skill `frontroom-deploy` and its script `site`. [What was tried](../src/frontroom/.agents/skills/frontroom-deploy/references/tried.md): no rented server yet |
| Private | The code of the examples, and `lab/`. Copy what you like, and it's yours |

## Which versions

[The table in the README](../README.md#compatibility-and-limitations) says what works together, what's tested for each change, and what was
only tried by hand. WebKit there is the engine that Playwright brings. It's close to Safari and isn't Safari: nobody has
tried that, or a phone in the hand.

## Out again

[Taking it out of a site](existing-site.md#take-it-out-again) is part of what's supported: our tests put Frontroom in a
Wagtail site, check that its addresses stay the same, and take it out without losing what editors wrote.

They do that with [several kinds of site](../tests/hosts/README.md), made for the tests: a block in a layout, pages in two languages, a user model without
`username`, an admin with rules of its own, two Wagtail sites in one project, and what `wagtail start` makes. Not tried: Wagtail's
workflows, `wagtail-localize` and other packages, data blocks in snippets, databases other than SQLite and PostgreSQL, and a real site of somebody else.

**Frontroom keeps no sites or customers apart.** `get_records` and your `ModelAdmin` do. [How to](extending.md#several-sites-and-languages).

## Next

[System checks](checks.md), [the changelog](../CHANGELOG.md), or back to [all documentation](README.md).
