# Changelog

## 0.1.0b3

2026-12-28. One experiment, tests and documentation. There's nothing to migrate in the package.

- **Experimental:** `frontroom.private`, for a block that shows visitors something of their own. Editors see made-up values in the preview, and the
  page stays out of shared caches. [The guide](docs/self-service.md) says what's left to you, which is most of it.
- The salon example: customers come back with an account, or with a link from an email that ends and that staff can stop. They see the state and
  the history of an appointment, move it and cancel it. **If you copied the salon:** its emails have the new link instead of `/bookings/CODE/`,
  which goes on working. The migration `salon.0002` adds two empty columns and three tables, and
  [going back deletes what's in them](docs/self-service.md#migrations-and-back-again).
- The restaurant example: a block with a guest's own orders, on the page *How it works*.
- [Extending Frontroom in your own project](docs/extending.md): your own markup, business rules, look and work for staff, several sites and
  languages, and what isn't possible yet.
- [The guide for an existing site](docs/existing-site.md) says in which order to begin, what often goes wrong, and four ways to take
  something out. New in the last one: blocks in a layout, `OwnedAdmin`, and what to do when the code is gone already.
- Tests that take [eight kinds of Wagtail site](tests/hosts/README.md) through that guide and back, on one database each.

## 0.1.0b2

2026-12-28. A correction for sites made with `frontroom new`, and documentation. Nothing to migrate, and Backroom 0.1.0b10 is still enough.

- [A page that leads to every guide](docs/README.md), and new ones: [a tutorial](docs/tutorial.md), [how it works](docs/how-it-works.md),
  [the examples](docs/examples.md) and [deployment](docs/deployment.md). The settings are listed in [the public API](docs/compatibility.md#settings).
- The skill's walkthrough is a copy of the tutorial now.
- In a site made with `frontroom new`, and in the examples, the list of all pages in Wagtail was a server error for `admin`, and the menu had no
  *Settings, Sites*. **A site made with 0.1.0b1** needs one line: add `"wagtail.sites"` above `"wagtail.users"` in `INSTALLED_APPS`. There's nothing to
  migrate.
- `frontroom.testing.GeneralChecks` opens the list and the form of each page in Wagtail, for each role. In a site without that line, the new check fails.

## 0.1.0b1

2026-12-28. The first version on PyPI: data blocks, public forms, one login, a theme for Backroom, `frontroom new`, a skill
for coding agents and six example sites.

- Data blocks work inside layouts, and more than once on a page. Each keeps its own search, errors and
  confirmation. Short addresses such as `?q=pottery` stay, unless two searches on the page have a `q`.
- New: `{% block_anchor %}`, `accepts_block()` and `get_data_blocks()`.
- A `ValidationError` from a form's `save()` is shown in the form. It was a server error.
- After sending a form, the searches on the page are kept.
- A guide to `OwnedAdmin`, with what it doesn't limit.
- A second skill, `frontroom-deploy`: a site on a server of its own, with Docker or Podman. Tried in
  virtual machines, not yet on a rented server.
- Live parts: one request for all that are due, one at a time, and none for a part that somebody is using.
  Old numbers get a note when there's no answer. A part that the server doesn't show any more is emptied.
- `live` is empty in Wagtail's preview and for a block without an id that lasts. Write
  `{% if live %} data-live="{{ live }}"{% endif %}`.
- A guide to live parts beside a form, and browser tests in CI.
- The restaurant example can be tried in two windows, step by step, and started again with `DATA_DIR`.
- `frontroom-deploy` with Podman: every release after the first was refused. A failed release and a rebuild from the
  backup alone were tried with it.
- The source distribution has only what belongs in it, and links in the README work on PyPI.
- A guide for a Wagtail site that exists: it keeps its addresses, and can take Frontroom out again without losing
  content. The skill said to use `site_patterns()` there, which moves Wagtail's admin to `/cms/`.
- `frontroom demo restaurant` shows the restaurant without a checkout. It needs the extra `demo`, and never uses a
  database of yours.
- `manage.py check` finds a missing mixin, a missing address for Backroom, and addresses that are taken twice. With
  `--deploy` also the settings of the demo, a cache that processes don't share, and a proxy that hides visitors' addresses.
  A site with its own checks that count warnings may see new ones. [Each has a page](docs/checks.md).
- The limit on public forms is strict in a cache that all processes share. Before, forms that came at the same moment
  could all get through with `DatabaseCache`, and each one started the ten minutes again.
- New middleware, off until you add it: `frontroom.middleware.health` with `/livez` and `/readyz`, and `request_id` for the
  log. The settings of `frontroom-deploy` have both, and `health` isn't in `config/server.py` any more.
- `frontroom-deploy` without a mail server: Wagtail's page to log in doesn't offer a mail for a forgotten password.
- `frontroom-deploy`: `site check-backup` said that a backup with damaged uploads can be restored, and `site restore` stopped
  halfway with one and left the site off. Now the check fails, and restoring puts back what can be read and says so.
- `frontroom-deploy` keeps the release to go back to, also after several that failed, and `site status` names it.
- `frontroom-deploy` without a mail server: the log had a mail of hundreds of lines for each error, beside the error itself.
- `lab/`, in the repository only: many people at once, and drills for what fails.
- The directory example shows 25 places at a time, on its map too. It showed all that it found: a page of 30 MB with 100,000
  places. A second list on the page keeps its own page and search, and *Show all* changes only its own.
- The directory, event and rentals examples run on PostgreSQL with `PGDATABASE`, as the others did.
- [What you can build on](docs/compatibility.md): what's supported, what's an experiment and what's private.
- For each change, CI also runs the tests on PostgreSQL, and a short round in Firefox and WebKit.
- The package names the licenses of what comes with it from others, beside MIT: BSD-2-Clause, 0BSD and OFL-1.1.
- Backroom 0.1.0b10 or later is needed. The theme uses only what Backroom promises to keep, and the strip behind the title is
  on forms too.
- The theme has no colour for the sidebar any more. **If you tried an earlier commit**, add `"SIDEBAR_COLOR": "#302161"` to
  `BACKROOM` for the purple it had, or [another colour](https://django-backroom.readthedocs.io/en/latest/guides/look.html#a-coloured-sidebar),
  and take colours of your own off `.br-sidebar`.
