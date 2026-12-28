# Small Web Days

Wagtail has the pages, at `/cms/`. Django Backroom has the data, at `/data/`. Both use one login.
An event of two days: timetable by room, speakers, tickets with a limit. The timetable updates by itself: change a session in Backroom while the first page is open.

## Run it

It needs Python 3.12 or later. From the root of the repository:

```sh
python -m venv .venv
. .venv/bin/activate          # on Windows: .venv\Scripts\activate
pip install -e . Pillow
cd examples/event
python manage.py migrate
python manage.py seed_event
python manage.py seed_website
python manage.py runserver
```

The website is at <http://localhost:8000/>, the login at <http://localhost:8000/cms/>. The password is
`example` for everyone:

| Name | Has |
| --- | --- |
| `admin` | Everything |
| `organiser` | The programme and the tickets |
| `door` | The tickets, to check people in |
| `writer` | Only the pages |

To start again, delete `db.sqlite3` and `media`, and go on from `migrate`.
`python manage.py test website` runs the tests.
