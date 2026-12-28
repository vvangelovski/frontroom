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
