# __NAME__

Wagtail has the pages, at `/cms/`. Django Backroom has the data, at `/data/`. Both use one login.
What the site has to do is in [SPEC.md](SPEC.md).

## Run it

It needs Python 3.12 or later. In this folder:

```sh
python -m venv .venv
. .venv/bin/activate          # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py makemigrations   # the first time, and after changing models
python manage.py migrate
python manage.py seed_website
python manage.py runserver
```

The website is at <http://localhost:8000/>, the login at <http://localhost:8000/cms/>. The password is
`example` for everyone:

| Name | Has |
| --- | --- |
| `admin` | Everything |
| `writer` | Only the pages |

To start again, delete `db.sqlite3` and `media`, and go on from `migrate`.
`python manage.py test website` runs the tests.

## Where things are

| Folder | What's in it |
| --- | --- |
| `__DATA__` | The models, their admin and the numbers on the first page of `/data/` |
| `website` | The pages, their blocks, the forms for visitors, templates and `site.css` |

What every such site needs comes from the package
[frontroom](https://github.com/vvangelovski/frontroom).

## Before it goes public

For a server of your own, the skill `frontroom/.agents/skills/frontroom-deploy` in the installed package does
the first five points below, and backups.

The settings and the passwords here are for your own computer. At least:

- `DEBUG=0`, a long random `SECRET_KEY`, `ALLOWED_HOSTS`, https with secure cookies, and no accounts
  from the seeds. `python manage.py check --deploy` finds more.
- `CSRF_TRUSTED_ORIGINS`, `WAGTAILADMIN_BASE_URL` and the site's address under Settings, Sites in Wagtail.
- PostgreSQL: `pip install "psycopg[binary]"`, and put the name of the database in `PGDATABASE`. `PGHOST`, `PGUSER`
  and `PGPASSWORD` work too.
- A cache that all processes share: the limit on public forms counts in it.
- The address of visitors, if there's a proxy in front. Without it all visitors share one limit.
- Everything in `media` is public to anyone who has its address. Private files need a folder of their
  own and a view that checks who's asking.
- Something that sends email, if anything on the site promises one.
- How long you keep what strangers send, and who deletes it.
- Map tiles: OpenStreetMap's own servers aren't for busy sites, and they see your visitors' addresses.
