# Cowlick

A made-up hair salon. Wagtail has the pages, at `/cms/`. Django Backroom has the data, at `/data/`. Both use
one login. Visitors choose a service, a stylist and a free time, and can move or cancel it themselves. The
front desk watches the day fill up. What the site has to do is in [SPEC.md](SPEC.md).

## Run it

It needs Python 3.12 or later. From the root of the repository:

```sh
python -m venv .venv
. .venv/bin/activate          # on Windows: .venv\Scripts\activate
pip install -e . Pillow
cd examples/salon
python manage.py migrate
python manage.py seed_salon
python manage.py seed_website
python manage.py runserver
```

The website is at <http://localhost:8000/>, the login at <http://localhost:8000/cms/>. The password is
`example` for everyone:

| Name | Has |
| --- | --- |
| `admin` | Everything |
| `desk` | The front desk: every booking, time off, the stylists and their hours |
| `ivo` | A stylist: their own day and bookings |
| `writer` | Only the pages |
| `nora`, `tomas` | Two customers, with two appointments and one. For <http://localhost:8000/your-visits/> |

Open `/data/` as `desk` in one window and book something in another. It's on the board within five seconds.

The seeds are made around today. To start again, delete `db.sqlite3` and `media`, and go on from `migrate`.
`python manage.py test` runs the tests.

## Customers who come back

At `/your-visits/`, customers see their appointment, move it or cancel it. They get there by signing in, or with the private link in each email,
which opens that one appointment. The link ends a day after it, and the front desk can stop it before that: *Stop private links*, on
the page of a booking. *Access entries* in Backroom, for `admin`, says who came in and what they did.

[The guide](../../docs/self-service.md) has [a demo with two windows](../../docs/self-service.md#try-it-with-two-windows), who can do what, and what
happens to a link. It's an experiment.

## Emails and reminders

The example prints its emails instead of sending them. Those about a new, moved or cancelled booking appear
where `runserver` runs. Reminders go out a day before, each once:

```sh
python manage.py send_reminders              # now, for a cron job every ten minutes
python manage.py send_reminders --every 600  # or let it wait by itself
```

Two of these at once don't send twice. If the mail server refuses one, the next run tries again.

## How nobody is booked twice

A stylist's day is cut into quarters of an hour. Each booking owns a row in `Quarter` for every quarter it
takes, and the database allows one row for each stylist and quarter. `Booking.save()` writes them together with
the booking, so it also holds for the front desk and for scripts, on SQLite and on PostgreSQL. What the page
offered a minute ago doesn't matter: whoever comes second is told, and chooses again.

`QuerySet.update()` and `bulk_create()` go around `save()`, as always in Django. Don't use them to change
the time, stylist or status of a booking.

The tests let eight threads ask for the same time at once, and let two people move into each other's place.

## On PostgreSQL

```sh
pip install "psycopg[binary]"
PGDATABASE=cowlick python manage.py migrate   # PGHOST, PGUSER and PGPASSWORD work too
```

## Where things are

| Folder | What's in it |
| --- | --- |
| `salon/times.py` | Which times are free |
| `salon/booking.py` | Booking, moving and cancelling, for the website and Backroom alike |
| `salon/access.py` | Which booking a customer may see, by account or by link |
| `salon/board.py` | The day view. It's a part of Backroom's home page, which keeps itself up to date |
| `salon/letters.py` | The emails |
| `website` | The pages, their blocks, the form for visitors, templates and `site.css` |

## What's not in

Payment, SMS, making an account on the website, two services in one visit, repeating bookings, and dragging a booking to
another time on the board. A stylist has one customer at a time, also while colour takes.

## Before it goes public

- `DEBUG=0`, a long random `SECRET_KEY`, `ALLOWED_HOSTS`, https with secure cookies, and no accounts
  from the seeds. `python manage.py check --deploy` finds more.
- `WAGTAILADMIN_BASE_URL` is in the links of the emails. `CSRF_TRUSTED_ORIGINS`, and the site's address
  under Settings, Sites in Wagtail.
- An `EMAIL_BACKEND` that sends, and something that runs `send_reminders`.
- PostgreSQL, and a cache that all processes share: the limit on public forms counts in it.
- The address of visitors, if there's a proxy in front. Without it all visitors share one limit.
- The private links, in the log of the server in front: leave `/appointment/link/` out of it.
- How long you keep names, emails and phone numbers, and who deletes them.

## Licences

The typefaces are [Chango](website/static/website/fonts/chango.LICENSE) and
[Albert Sans](website/static/website/fonts/albert-sans.LICENSE), both under the SIL Open Font License. The logo and
everything else here is part of Frontroom.
