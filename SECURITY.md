# Security

Found a hole? [Report it privately](https://github.com/vvangelovski/frontroom/security/advisories/new).
Only the maintainer sees the report. Please don't open an issue for it, because everybody can read those.

What helps:

- The commit of Frontroom, and the versions of Django, Wagtail and Backroom.
- What somebody can do with it, and what they need for that: nothing, a login, or a certain permission.
- The steps, or a small site that shows it. Use made-up data and a site of your own.

One person looks after Frontroom, so there's no promise about how fast an answer comes.

## Which versions get corrections

Only the newest commit on `main`. When there's a correction, [the changelog](CHANGELOG.md) says so.

## What belongs here

The package, `frontroom new`, the examples, and the two skills with their scripts for a server.

For a hole in what Frontroom is built on, write to those who make it:
[Django](https://docs.djangoproject.com/en/stable/internals/security/),
[Wagtail](https://docs.wagtail.org/en/stable/contributing/security.html) or
[Django Backroom](https://github.com/vvangelovski/django-backroom/security/advisories/new).

## Known, and not a hole

- The names and passwords of the demos are public. They're for your own computer, and
  [a check](docs/checks.md) complains when a site with the demo's settings goes public.
- In the restaurant example, whoever has the address of a table can order while staff have that table open.
- `OwnedAdmin` limits what [its guide](docs/owners.md) says, and nothing else.
