# What Long Pepper has to do

A made-up chain of restaurants, with any number of them. Each line under "Must hold" and "Must never show" is a test.

## In one sentence

Guests read the menu of one restaurant and order from their table or for pickup; staff cook, bring and
take the money at the counter.

## Records

- **Restaurant** (`Branch`): name, address, phone, opening hours, whether it takes pickup orders, minutes
  a pickup order takes, its staff.
- **Section** and **dish**: one menu for the chain: name, description, price, what it contains, diet.
- **Dish at a restaurant** (`MenuItem`): sold out or not, and a price of its own if it has one.
- **Table**: a name and the random code in its QR code.
- **Visit** (`Sitting`): from opening a table to paying. At most one open per table.
- **Order**: from a table or for pickup, with lines that keep the name and price of that moment.
- **Call**: "a waiter, please" or "the bill, please".
- **Basket line**: what somebody has chosen and not sent. Deleted after a day.

## Statuses

| Record | Status | Who moves it on | What the guest sees |
| --- | --- | --- | --- |
| Order | new | the kitchen: Start | In line at the kitchen |
| Order | cooking | the kitchen: Ready | Being cooked |
| Order | ready | a waiter: Served, or Collected and paid | Ready |
| Order | done | nobody | Served, or collected |
| Order | cancelled | a waiter or manager | Cancelled |
| Visit | open, closed | a waiter | Can order, or can only read the menu |

## People

| Role | Wagtail | Backroom | Kitchen and floor screens |
| --- | --- | --- | --- |
| admin | yes | everything | all restaurants |
| Head office | no | everything about the restaurants, all of them | all |
| Manager | no | dishes, tables, orders and hours of their restaurants | theirs |
| Waiter | no | visits and orders of theirs, to look at | floor, of theirs |
| Cook | no | dishes of theirs, to mark sold out | kitchen, of theirs |
| writer | yes | no | no |

## Pages

- Home and "How it works": Wagtail. Home has blocks with the restaurants and favourite dishes,
  and "How it works" one with what this browser has ordered in the last day.
- `/at/`: all restaurants, with a search if there are more than six.
- `/at/old-mill/`: the menu of one restaurant, and pickup orders.
- `/t/CODE/`: the same menu for one table. This is what the QR code opens.
- `/orders/CODE/`: how far one order is.
- `/service/old-mill/kitchen/`, `/floor/` and `/cards/`: for staff.

## What strangers can send

- **An order from a table**: dishes, how many, a remark. Only while staff have the table open.
- **An order for pickup**: the same, with a name, a phone number and a time. Only while open.
- **A call** from a table that's open.

## Must hold

- A table that isn't open takes no orders and no calls. Closing it stops them at once.
- A sold-out dish can't be ordered, also when it sold out after somebody chose it.
- Prices come from the menu, never from the guest. A later price change doesn't change an order.
- Pressing "Send" twice makes one order. So does pressing "Call a waiter" ten times.
- Two orders at the same moment get different numbers.
- A table can't be closed as paid while the kitchen still works on something for it.
- Two people who press the same button move an order on once.
- Staff of one restaurant can't see or change anything of another, whatever address they type.
- A chain can have any number of restaurants. No list leaves one out, and pages don't ask the database more
  often because there are more.
- At most 20 of a dish and 60 things in an order, 8 orders waiting for a table, 3 for a pickup guest.

## Must never show

- Names and phone numbers of guests, dishes and restaurants that aren't on the website.
- What another table ordered.

## Look

A string of long peppers, green when they're picked and red when they're ready. An order does the same.

## Not now

Paying online, reservations, moving or joining tables, buffets, extras and sizes with a price, separate
screens for bar and kitchen, printing tickets, pictures of dishes, accounts for guests, messages by phone or
email, other languages, ordering before opening time, holidays.
