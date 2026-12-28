# Skopje Mends

Wagtail has the pages, at `/cms/`. Django Backroom has the data, at `/data/`. Both use one login.
A directory of places that repair things: search, map, people send places in, editors publish them, owners edit their own entry.

## Run it

It needs Python 3.12 or later. From the root of the repository:

```sh
python -m venv .venv
. .venv/bin/activate          # on Windows: .venv\Scripts\activate
pip install -e . Pillow
cd examples/directory
python manage.py migrate
python manage.py seed_places
python manage.py seed_website
python manage.py runserver
```

The website is at <http://localhost:8000/>, the login at <http://localhost:8000/cms/>. The password is
`example` for everyone:

| Name | Has |
| --- | --- |
| `admin` | Everything |
| `editor` | The data. Publish the place that waits under “To review” |
| `owner` | The data, but only their own entry |
| `writer` | Only the pages |

The list shows 25 places at a time, and the map shows those same 25. Two of these lists can be on one page: each keeps its own
search and its own page in the address. `ON_A_PAGE` in [`website/blocks.py`](website/blocks.py) is the number.

To start again, delete `db.sqlite3` and `media`, and go on from `migrate`.
`python manage.py test website` runs the tests. With `psycopg[binary]` installed and `PGDATABASE` set, all of this uses PostgreSQL.
