# Changelog

## Unreleased

The first version: data blocks, public forms, one login, a theme for Backroom, `frontroom new`, a skill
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
