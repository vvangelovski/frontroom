# Pitfalls, by symptom

A new site avoids those marked (done). They're here for when you change it, or bring an existing project.

## Setup

| Symptom | Cause and cure |
| --- | --- |
| Saving or deleting a page: "Multiple instances of the modelsearch app". `check` finds nothing | `INSTALLED_APPS` has `modelsearch` beside `wagtail.search`. List only `wagtail.search` (done) |
| On PostgreSQL, `check` stops with "'django.contrib.postgres' must be in INSTALLED_APPS" | Wagtail's search needs it there, and only there: it can't be loaded without psycopg. The settings add it when `PGDATABASE` is set (done) |
| Images, documents and tags show in Backroom | They register with Django's admin. Unregister them before `site_urls()` (done) |
| Logging in goes round in circles | Somebody with only one admin is sent to the other. One login view for both (done) |
| Own pages give 404 | Wagtail answers everything that's left. Put your URLs above `site_patterns` |
| The browser asks releases.wagtail.org or gravatar.com | `WAGTAIL_ENABLE_UPDATE_CHECK = False`, `WAGTAIL_GRAVATAR_PROVIDER_URL = None` (done) |
| "Account" in Wagtail can't be saved | It needs a first name, last name and email. `make_user` sets them; accounts of a copied app may lack them |
| Nobody knows who "Editors" are | Those are Wagtail's groups. `make_website` calls them "Website writers" and "Website publishers". Give data roles other names |
| A new account can't get into Backroom | Wagtail's form has no "staff status". Make such accounts in Backroom |
| A rule passes in one test and not in real life | The model changed and the migration didn't. `GeneralChecks` looks for that |

## Data and safety

| Mistake | Instead |
| --- | --- |
| A draft shows in one place only, such as a map or a choice | One method for what's public, used everywhere |
| A contract in a `FileField` is open to anyone with the address | `MEDIA_ROOT` is public. Private files go elsewhere, behind a view that checks |
| A list with owner, exact address or lock code in it | Go through each field of a copied model and decide. Put seeded values in `hidden` |
| A public form with `fields = "__all__"` or an editable status | Name the fields. Test by posting a status and a price |
| `no-referrer` on a page with a secret address and a form: the browser hides where the form came from, and Django answers 403 | `same-origin`. Other sites don't get the address either |
| The limit on public forms with a cache of one process, or behind a proxy | `check --deploy` says so: `frontroom.W101` and `W102` |
| Tests of a form only with good data | Also: the honeypot filled in, yesterday, the year 9999, 10^20, a hidden record's number |
| "karpos" doesn't find "Karpoš" | SQLite doesn't know accents. On PostgreSQL, `unaccent`. Otherwise say so |

## Look

| Symptom | Cause and cure |
| --- | --- |
| The logo is missing in Backroom on a phone | An SVG with only a `viewBox`. Add `width` and `height` |
| Borders or colours are wrong inside one part | An inline variable has a name that `frontroom/site.css` uses, such as `--line` or `--mark`. Choose another name |
| Backroom stays light when dark was chosen by hand | Use `light-dark()` in the theme, not a media query (done) |
| Colours in the sidebar can't be read | Don't choose them one by one: `"SIDEBAR_COLOR"` in `BACKROOM`, as `#rrggbb` or `"accent"`, works them all out. With it, `light-dark()` on `.br-sidebar` always gives the dark one |
| "9 a.m." in Backroom, "09:00" on the website | Backroom follows the language. The templates here say `H:i`. Choose one for both |

Backroom's theme here, `backroom-theme.css`, uses only variables and classes that Backroom promises to keep.

## Tests and tools

| Symptom | Cause and cure |
| --- | --- |
| A test says "the editor publishes it" but sets the status itself | `self.press(record, "Publish")` really presses it, with that person's permissions |
| `TypeError` with `page.context["actions"]` | They're objects with `.label` and `.url`, not dicts. Use `self.buttons(record)` |
| Slow tests | Passwords. `SiteChecks` uses a fast hasher |
| Formatting changed a copied app | Leave out code that isn't yours, so that it can still be compared |
| The browser check can't find Chromium | `CHROMIUM=/path/to/chromium` |
| Map tiles are reported as another host | `--allow tile.openstreetmap.org` |
| The seeds read badly on the page | Look at them: the summary repeated in the description, thanks for an email that nobody sends |
