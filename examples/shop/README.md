# Mild Panic

A made-up hot sauce maker who fills about a hundred bottles at a time. Wagtail has the pages, at `/cms/`.
Django Backroom has the sauces, batches and orders, at `/data/`. Both use one login. What the site has to do
is in [SPEC.md](SPEC.md). It suits anything that's made in small batches: soap, candles, coffee, prints.

## Run it

It needs Python 3.12 or later. From the root of the repository:

```sh
python -m venv .venv
. .venv/bin/activate          # on Windows: .venv\Scripts\activate
pip install -e . Pillow "stripe>=17.2,<18"
cd examples/shop
python manage.py migrate
python manage.py seed_shop
python manage.py seed_website
python manage.py runserver
```

The website is at <http://localhost:8000/>, the login at <http://localhost:8000/cms/>. The password is
`example` for everyone:

| Name | Has |
| --- | --- |
| `admin` | Everything |
| `maker` | The shop: sauces, recipes, batches, orders, shipping prices |
| `packer` | The orders, to pack and send. Sees the batches |
| `writer` | Only the pages |

Buy something, then find it at `/data/` as `packer`. The emails appear where `runserver` runs.

The seeds are made around today. To start again, delete `db.sqlite3` and `media`, and go on from `migrate`.
`python manage.py test` runs the tests.

## Payments

Without a key, a page asks whether to pretend that you paid. It works only with `DEBUG` on.

With a key, customers pay on Stripe's own page, and no card number gets to this site. Take the test key of your
Stripe account, and let the [Stripe CLI](https://docs.stripe.com/stripe-cli) pass on its messages:

```sh
stripe listen --forward-to localhost:8000/payments/stripe/   # shows the secret that starts with whsec_
STRIPE_SECRET_KEY=sk_test_... STRIPE_WEBHOOK_SECRET=whsec_... python manage.py runserver
```

The card 4242 4242 4242 4242 pays, with any date ahead and any code. On a real site, add `/payments/stripe/`
as a webhook in Stripe, with the events `checkout.session.completed` and `checkout.session.expired`.

The tests stand in for Stripe, and the calls were checked against its mock server. **Nobody has tried
this example with a real Stripe account yet**, so do that first.

## What has to run beside it

```sh
python manage.py shop_chores              # for a cron job every ten minutes
python manage.py shop_chores --every 600  # or let it wait by itself
```

It closes orders that nobody paid, after asking Stripe whether that's so. It deletes them after two weeks. It
tries refunds again that didn't work, and sends the emails about new dates and about sauces that are back. Two
of these at once don't send twice.

## How no bottle is sold twice

What's left of a batch isn't stored anywhere. It's the bottles that were filled, minus those kept back and those in
orders. An order that isn't paid yet holds its bottles for 40 minutes. Whoever orders locks the batches first,
in the same order as everybody else, so of two people who want the last bottle one gets it.

The customer pays what they saw. If a price, a date or the stock changed in the meantime, the page shows it and asks
again. A payment counts once, however often Stripe reports it. One that comes too late, when somebody else has the
bottles, goes back by itself.

The tests let several people buy the last bottles at once. SQLite lets one write at a time anyway, so run them
on PostgreSQL too when you change something there:

```sh
pip install "psycopg[binary]"
PGDATABASE=shop python manage.py test   # PGHOST, PGUSER and PGPASSWORD work too
```

## Batches

A batch is planned, on sale, or pulled. While it's planned, the website says when the sauce is back, or takes a
number of orders in advance. Those are paid at once, because a bank doesn't keep a card's money reserved for weeks. Customers
can cancel them until the batch is bottled. If the date moves, one button tells everyone who waits.

When a batch goes on sale, its label is kept as it was printed, also if the recipe changes later. If something's
wrong with a batch, pull it: it can't be sold or sent, and Backroom lists who got it.

The label comes from the recipe: ingredients by weight, allergens in bold, percentages where you want them.
It follows the rules of the EU for selling food at a distance as far as we understand them. It's no legal advice.

## Where things are

| Folder | What's in it |
| --- | --- |
| `shop/stock.py` | What can be bought, and what a basket costs |
| `shop/orders.py` | Everything that can happen to an order or a batch, for the website and Backroom alike |
| `shop/payments.py` | Stripe, and nothing else knows about it |
| `shop/letters.py` | The emails |
| `shop/management/commands/shop_chores.py` | What runs beside it |
| `website` | The pages, their blocks, the basket, templates and `site.css` |

## What's not in

VAT and invoices, accounts for customers, discount codes, returns, giving back a part of an order, subscriptions,
labels of a parcel service, and other currencies than the euro. A refund that somebody makes in Stripe's
dashboard isn't noticed here: make it in Backroom.

## Before it goes public

- `DEBUG=0`, a long random `SECRET_KEY`, `ALLOWED_HOSTS`, https with secure cookies, and no accounts
  from the seeds. `python manage.py check --deploy` finds more, also a missing Stripe key.
- `WAGTAILADMIN_BASE_URL`: Stripe sends customers back there, and it's in the links of the emails.
  `CSRF_TRUSTED_ORIGINS`, and the site's address under Settings, Sites in Wagtail.
- An `EMAIL_BACKEND` that sends, and something that runs `shop_chores`.
- `SHOP_ADDRESS`, which is on every label, and terms, privacy and a way to reach you: a shop needs them by law.
- PostgreSQL, and a cache that all processes share: the limit on public forms counts in it.
- The address of visitors, if there's a proxy in front. Without it all visitors share one limit.
- How long you keep names and addresses. You need them for the taxes and for recalls, but not for ever.

## Licences

The typefaces are [Climate Crisis](website/static/website/fonts/climate-crisis.LICENSE) and
[Familjen Grotesk](website/static/website/fonts/familjen-grotesk.LICENSE), both under the SIL Open Font License.
The logo, the bottles and everything else here is part of Frontroom.
