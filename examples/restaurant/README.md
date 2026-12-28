# Long Pepper

A made-up chain of restaurants with one menu. Guests scan the QR code on their table, order, and call a waiter,
or order for pickup. There are two restaurants, until you ask for more. Wagtail has the pages, at `/cms/`.
Django Backroom has the data, at `/data/`. Staff have screens of their own, at `/service/`. All three use one
login. What the site has to do is in [SPEC.md](SPEC.md).

## See it

It needs Python 3.12 or later and a browser. No git clone, no Node, no Docker and no database server. In
[an environment of its own](https://docs.python.org/3/library/venv.html):

```sh
pip install "frontroom[demo]"
frontroom demo restaurant
```

After about half a minute it prints two addresses, one for the kitchen and one for a guest, and what to do in each. Open
the guest's in a private window. Ctrl+C stops it and deletes what it made.

Everything it writes is in a new temporary folder. Settings of another project in your shell, such as `PGDATABASE` or
`DJANGO_SETTINGS_MODULE`, don't reach it, and only this computer can open it. `--port 8010` takes another port, and `--open`
opens the kitchen in your browser.

[Try it with two windows](#try-it-with-two-windows) goes through the same in more detail.

## Work on it

> **Is `PGDATABASE` set in your shell? `unset` it before any of these commands.** They would use that database. The seeds are
> for an empty one, and `seed_website` replaces the pages that are there. `echo $PGDATABASE` shows it. `frontroom demo` above
> doesn't have this problem.

This needs git too. On Debian and Ubuntu, `venv` is a package of its own, such as `python3.12-venv`.

```sh
git clone https://github.com/vvangelovski/frontroom
cd frontroom
python3 -m venv .venv
. .venv/bin/activate             # on Windows: py -m venv .venv, then .venv\Scripts\activate
pip install -e ".[demo]"         # with segno, which draws the QR codes
cd examples/restaurant
python manage.py migrate
python manage.py seed_dining
python manage.py seed_website
python manage.py runserver
```

The website is at <http://localhost:8000/>. Is that port taken? Add another one, as in `runserver 8010`, and use it in
the addresses below. The password is `example` for everyone:

| Name | Has |
| --- | --- |
| `admin` | Everything |
| `office` | Head office: all restaurants, the menu and its prices |
| `mill-manager`, `station-manager` | One restaurant: its dishes, tables, hours and orders |
| `mill-waiter`, `station-waiter` | Tables, calls, and bringing what's ready |
| `mill-cook`, `station-cook` | The kitchen screen, and marking dishes as sold out |
| `writer` | Only the pages |

## Try it with two windows

One window is the staff's. The other is a guest's phone, so it has to be a **private window** or another browser:
then it isn't logged in. Put them side by side. Don't reload anything: both look for news every three or four
seconds, while they can be seen.

![A guest's phone beside the kitchen, three times: the order arrives, is being cooked, and a dish that sold out is refused](../../docs/images/restaurant-two-windows.webp)

| | Where | Do this | What you see |
| --- | --- | --- | --- |
| 1 | Staff | Open <http://localhost:8000/service/old-mill/floor/> and log in as `mill-manager`, password `example` | The tables of Old Mill. Table 4 is open, and somebody there has ordered already |
| 2 | Staff | At table 4, copy the address of the link *Order for them* | An address like `/t/3rvhuwjrc8eb/`. It's what the QR code on that table has in it, and it's different in each copy of this site |
| 3 | Guest | Open that address in the private window | *Table 4*, and the menu with a button *Add* at each dish |
| 4 | Staff | Follow *Kitchen* at the top | The orders to start, and those that are cooking |
| 5 | Guest | Add a *Coffee*, at the bottom of the menu. Press *Check and send*, then *Send to the kitchen* | *Order 4 is at the kitchen.* Remember the number |
| 6 | Staff | Wait | A new ticket with that number, *Table 4* and the coffee |
| 7 | Staff | Press *Start* on it, then *Ready* | At the guest: *Being cooked*, then *Ready*, and the pepper turns from green to red |
| 8 | Staff | Follow *Tables*, and press *Served* at that order | At the guest: *Served* |

### The kitchen runs out

| | Where | Do this | What you see |
| --- | --- | --- | --- |
| 1 | Guest | Add a *Shopska* and a *Coffee*, press *Check and send*, and stop there | Both, not sent yet |
| 2 | Staff | In *Kitchen*, press *Shopska* under *What we're out of* | *Sold out* beside it |
| 3 | Guest | Press *Send to the kitchen* | *Just sold out: Shopska. Take it off your order, and send the rest.* Nothing was sent |
| 4 | Guest | Press the minus at Shopska, then *Send to the kitchen* | The order goes, with the coffee alone |

The menu shows *Sold out* by itself. The page *Check and send* doesn't: it says so when the guest sends or changes
something. That page has a form that somebody is filling in, so it stays as it is. The rule isn't on the page
anyway. `place_order()` in [`dining/service.py`](dining/service.py) looks again while it saves.

### Whose work that was

| Part | Where it comes from | Change it |
| --- | --- | --- |
| The first page and *How it works* | **Wagtail**, at `/cms/` | Log in as `writer` and change a heading |
| Dishes, prices, tables, and the list of all orders | **Backroom**, at `/data/`, from an ordinary `admin.py` | Log in as `office`, change the price of Coffee, and watch the guest's menu |
| The menu that takes orders, the screens for staff, and the rules | **This example's own Django code**: `website/views.py`, `dining/screens.py` and `dining/service.py` | In an editor |
| The restaurants and favourites on the first page, one login for everyone, and the matching look | **Frontroom** joins the two: `website/blocks.py` has the blocks | |

The screens here keep up in [a way of their own](#how-live-works). For parts of a Wagtail page that do, Frontroom has
[another one](../../docs/live.md).

### More to try

- Order something, then open *How it works* on the same phone. Its last part is [a block with the guest's own orders](../../docs/self-service.md).
- Press *Turn sound on* in the kitchen, and order something.
- Call a waiter, or ask for the bill. It's in *Tables*. Once everything is served, press *Paid, close*: the guest's
  page stops taking orders.
- Order for pickup at *Station*, which is open day and night. Old Mill only takes pickup orders from 11.

### Start again

Stop the server, and give it a new empty folder. Nothing is deleted:

```sh
export DATA_DIR=$(mktemp -d)     # in PowerShell: $env:DATA_DIR = "C:\some\new\folder"
python manage.py migrate
python manage.py seed_dining
python manage.py seed_website
python manage.py runserver
```

Without `DATA_DIR`, the site is back at the first one: `db.sqlite3` and `media` in this folder. Log in again after a
change, and take the address of the table again. The accounts have a password that everyone knows, so this is for your own
computer only. The seeds refuse to run without `DEBUG`, or where there are restaurants already.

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
