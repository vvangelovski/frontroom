# Sandhaven Stays

Wagtail has the pages, at `/cms/`. Django Backroom has the data, at `/data/`. Both use one login.
Six holiday homes: search by days, a calendar of free nights, a price, a request to book. The app `homes` is an unchanged copy of Django Backroom's rentals example.

## Run it

It needs Python 3.12 or later. From the root of the repository:

```sh
python -m venv .venv
. .venv/bin/activate          # on Windows: .venv\Scripts\activate
pip install -e . Pillow
cd examples/rentals
python manage.py migrate
python manage.py seed_rentals
python manage.py seed_website
python manage.py runserver
```

The website is at <http://localhost:8000/>, the login at <http://localhost:8000/cms/>. The password is
`example` for everyone:

| Name | Has |
| --- | --- |
| `admin` | Everything |
| `bookings` | Bookings and guests. Confirm a request |
| `homes` | The homes |
| `cleaner` | The cleanings |
| `writer` | Only the pages |

To start again, delete `db.sqlite3` and `media`, and go on from `migrate`.
`python manage.py test website` runs the tests.
