# Long Pepper

A made-up chain of restaurants with one menu. Guests scan the QR code on their table, order, and call a waiter,
or order for pickup. There are two restaurants, until you ask for more. Wagtail has the pages, at `/cms/`.
Django Backroom has the data, at `/data/`. Staff have screens of their own, at `/service/`. All three use one
login. What the site has to do is in [SPEC.md](SPEC.md).

## Run it

It needs Python 3.12 or later. From the root of the repository:

```sh
python -m venv .venv
. .venv/bin/activate          # on Windows: .venv\Scripts\activate
pip install -e . Pillow segno    # segno draws the QR codes
cd examples/restaurant
python manage.py migrate
python manage.py seed_dining
python manage.py seed_website
python manage.py runserver
```

The website is at <http://localhost:8000/>. The password is `example` for everyone:

| Name | Has |
| --- | --- |
| `admin` | Everything |
| `office` | Head office: all restaurants, the menu and its prices |
| `mill-manager`, `station-manager` | One restaurant: its dishes, tables, hours and orders |
| `mill-waiter`, `station-waiter` | Tables, calls, and bringing what's ready |
| `mill-cook`, `station-cook` | The kitchen screen, and marking dishes as sold out |
| `writer` | Only the pages |

To start again, delete `db.sqlite3` and `media`, and go on from `migrate`.

## Try it in five minutes

1. Log in as `mill-manager` at <http://localhost:8000/service/> and open *Kitchen* and *Tables* of Old Mill in
   two windows. Press *Turn sound on* in the kitchen.
2. In *Tables*, open table 7 and follow *Order for them*. In a private window, that address is a guest's phone.
3. Order something. It's in the kitchen within three seconds. Press *Start* and *Ready*, and watch the pepper on
   the guest's page turn from green to red.
4. Mark a dish as sold out in the kitchen, and see it change in the menu.
5. Call a waiter, ask for the bill, and then close the table. The guest's page stops taking orders.
6. Order for pickup at *Station*, which is open day and night. Old Mill only takes pickup orders from 11.

**With a real phone** on the same network: `ALLOWED_HOSTS=192.168.1.20 python manage.py runserver 0.0.0.0:8000`
with your computer's own address, then open `/service/old-mill/cards/` at that address and scan a card.

## More restaurants

There's no limit. `python manage.py seed_dining --restaurants 12` starts with twelve, up to 32. Only the first two have staff
accounts, so look at the others as `office`.

To open a new one, log in as `office` and add it under *Restaurants*, with its hours, tables and staff on the same page. Then
press *Add all missing dishes*, take away what it doesn't have, and print its QR cards. Until *On the website* is ticked,
guests don't see it.

With more than three, the menu at the top has one link to all of them. With more than six, that page has a search, and
head office sees a line for each instead of buttons.

## Where things are

| Folder | What's in it |
| --- | --- |
| `dining` | Restaurants, menu, tables and orders. `service.py` has all the rules, `screens.py` the screens for staff |
| `live` | Pages that keep up by themselves. Knows nothing about restaurants |
| `website` | Pages, the menu for guests, ordering, and the look |

## Make it another restaurant's

- **Name:** `WAGTAIL_SITE_NAME` in the settings, `config/urls.py`, the footer in `website/templates/frontroom/base.html`
  and the three pictures `logo.svg`, `mark.svg` and `icon.svg`.
- **Look:** the variables at the top of `website/static/website/site.css`, `string.svg` on the first page, and
  `pepper.html`, which shows how far an order is.
- **Money:** `RESTAURANT["MONEY"]`, such as `"{} ден"`.
- **Menu, restaurants, tables, staff:** all in Backroom. Then delete the seeds.

## How "live" works

An open page asks every three or four seconds for a short fingerprint of what it shows, and loads itself again only
when that's different. Turbo then changes only what differs. There's no second server to run. It costs a few small
queries for each open page, and stops while a phone is locked. Screens say so when there's no connection, and catch
up afterwards.

## Tests

```sh
python manage.py test website.tests
pip install playwright && playwright install chromium
python manage.py test website.test_browser        # a phone, the kitchen and a waiter at once
```

Tests of people who press at the same moment need PostgreSQL: `pip install "psycopg[binary]"`, and set `PGDATABASE`,
`PGHOST` and `PGUSER`. Without it they're skipped.

## Good to know

- **Anyone with a table's address can order while that table is open**, from anywhere. Staff see each order, there are
  limits, and *New QR code* in Backroom ends an old card. A stricter version could ask for a number that staff say.
- "Paid, close" records that the visit is over. It doesn't take money, print a receipt or talk to a till.
- Drinks show in the kitchen too. A screen for the bar comes later.
- Guests' names and phone numbers stay in the orders until somebody deletes them. Decide how long to keep them.

## Before it goes public

The settings and the passwords are for your own computer. At least:

- `DEBUG=0`, a long random `SECRET_KEY`, `ALLOWED_HOSTS`, https with secure cookies, and no accounts from the seeds.
  `python manage.py check --deploy` finds more.
- `CSRF_TRUSTED_ORIGINS`, `WAGTAILADMIN_BASE_URL` and the site's address under Settings, Sites in Wagtail.
- PostgreSQL, and a cache that all processes share: the limit on pickup orders counts in it.
- The address of visitors, if there's a proxy in front. Without it all pickup guests share one limit.
- Print the QR cards at the final address.
- What the law asks of a restaurant: allergens, receipts, privacy. This example doesn't know any of that.

## Licences

The typefaces are [Yanone Kaffeesatz](website/static/website/fonts/yanone-kaffeesatz.OFL.txt) and
[Commissioner](website/static/website/fonts/commissioner.OFL.txt), both under the SIL Open Font License.
[Turbo](live/static/live/vendor/turbo.LICENSE) is under the MIT license, and
[Idiomorph](live/static/live/vendor/idiomorph.LICENSE), inside it, under 0BSD. The peppers and everything else here
are part of Frontroom.
