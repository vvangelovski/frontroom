# Examples

Six complete sites with made-up data and tests. Each one shows something that you can take for your own. The code is under the MIT license, so copy
what you like.

The restaurant runs with [two commands](../README.md#try-the-restaurant). The others need a checkout of the repository, and the README of each
has the commands. The password is `example` for every account. Press a picture to see it in full size.

## Rentals

**[Holiday homes](../examples/rentals/README.md)** with a search by days, a calendar of free nights, and requests to book.

**Take from it:** stays that can't overlap. The dates are checked again when the request is saved, not only in the calendar.

What visitors see:

[![Holiday homes with a search for free nights](images/rentals-website.webp)](images/rentals-website.webp)

The same page in Wagtail's editor, where somebody writes the text and places the block with the homes:

[![The page with the homes in Wagtail's editor, with its title, intro and blocks](images/rentals-pages.webp)](images/rentals-pages.webp)

The records in Backroom, where staff confirm a booking:

[![The list of bookings, with a button to confirm a request](images/rentals-data.webp)](images/rentals-data.webp)

## Restaurant

**[A small chain of restaurants](../examples/restaurant/README.md)** with a QR code on each table, orders for pickup, and a screen for the
kitchen.

**Take from it:** staff who see only their own branch, and a service that refuses a dish which sold out a moment ago.

[![The menu of a table on a phone, what was chosen, and an order whose pepper turns red when it's ready](images/restaurant-website.webp)](images/restaurant-website.webp)

[The order, the kitchen and a dish that sells out, step by step](images/restaurant-two-windows.webp) is one tall picture.

## Directory

**[Places that repair things](../examples/directory/README.md)**, with a search and a map. Visitors send in a place, and editors publish it.

**Take from it:** [pagination](blocks.md#pagination) that keeps the search, and owners who can change only their own entry.

## Event

**[Two days of talks](../examples/event/README.md)** with a timetable by room, and tickets.

**Take from it:** the last ticket is sold once, also when several people press at the same moment. The timetable is a [live part](live.md).

[![A timetable with two rooms side by side](images/event-website.webp)](images/event-website.webp)

[![The sessions in Backroom, with a notice for each that can be changed in the list](images/event-data.webp)](images/event-data.webp)

## Salon

**[Appointments at a hair salon](../examples/salon/README.md)**, by the quarter hour. Customers can move or cancel theirs.

**Take from it:** a rule in the database that keeps a stylist from being booked twice. The reminders by email are the example's own code.

**An experiment:** customers sign in, or open a private link from an email, to [see, move or cancel their own](self-service.md).

[![The free quarter hours of the day, drawn as the teeth of a comb](images/salon-website.webp)](images/salon-website.webp)

[![The bookings of each stylist side by side in Backroom, with a button for who has arrived](images/salon-data.webp)](images/salon-data.webp)

## Shop

**[Hot sauce in small batches](../examples/shop/README.md)**, with limited stock, orders in advance and shipping by weight.

**Take from it:** stock that's counted from the orders instead of stored, so it can't drift. The payments with Stripe are the example's own code, and
nobody has tried them with a real account yet.

[![Seven bottles on a shelf, each as full as what's left of its batch](images/shop-website.webp)](images/shop-website.webp)

[![What to pack today in Backroom, and how many bottles each batch has left](images/shop-data.webp)](images/shop-data.webp)

## Next

[The tutorial](tutorial.md) builds a smaller site from the beginning. [How it works](how-it-works.md) explains the parts they share.
