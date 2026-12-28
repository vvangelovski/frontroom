# What Cowlick has to do

## In one sentence

People pick a service, a stylist and a free time, and leave with an appointment that they can move or
cancel themselves. The salon sees the day fill up while it happens.

## Records

- **Service**: name, group (cuts, colour, care), about, minutes, price, "from", on the website.
- **Stylist**: name, about, the services they do, their account, on the website, their phone number.
- **Working hours**: stylist, weekday, from, until. A break is the gap between two rows.
- **Time off**: stylist, or nobody for the whole salon; from, until, why.
- **Booking**: service, stylist, start, minutes, price as it was when booked, name, email, phone, a note
  from the customer, the salon's own note, status.
- **Quarter**: one quarter of an hour of one stylist, taken by one booking. Nobody edits these.
- **Event**: what happened to a booking, for its customer. Written when it's saved, never made up later.
- **Private link**: a way to one booking, until a day after it or until staff stop it. Only a fingerprint is kept.
- **Access entry**: who came in with an account or a link, and what they did. For the salon only.

## Statuses

| Record | Status | Who moves it on | On the website? |
| --- | --- | --- | --- |
| Booking | booked | made online or by the front desk | its own page, and the time is taken |
| | arrived | front desk, the stylist | its own page |
| | done | front desk, the stylist | its own page |
| | didn't come | front desk, the stylist | its own page. The time is free again |
| | cancelled | the customer, the front desk | its own page. The time is free again |

## People

| Role | Wagtail | Backroom | Sees and changes |
| --- | --- | --- | --- |
| admin | yes | yes | everything |
| desk | no | yes | all bookings, the stylists with their hours, and time off; reads services |
| ivo (a stylist) | no | yes | their own day and bookings. Marks arrived, done, didn't come |
| writer | yes | no | the pages |
| nora, tomas (customers) | no | no | their own bookings, on the website |

## Pages

- Front page: the free times of the next open day, the price list, the stylists. Written in Wagtail, with
  blocks for the three.
- Prices, and Find us: by hand in Wagtail, the first with the price list.
- One service with its free times, and the form to book: from the records.
- Your visits: written in Wagtail, with a block for one booking and one for the list of an account.
- One booking, and the page to move it: from the records, at an address nobody can guess. From before there was *Your visits*.
- A page to ask for a new link.

## What strangers can send

- A booking: time, stylist, name, email, phone, note. It's booked at once; nobody has to confirm it. They get
  its page, and an email with a private link.
- On that page, and on *Your visits*: cancel, or move to another free time. Both until 3 hours before the start.
- An email address, to get a new link. The answer is the same whether we know the address or not.

## Must hold

- A stylist has one customer at a time, also when two people send at the same moment, and also when the
  front desk saves while somebody books online.
- When a move fails, the old time is still theirs.
- Online, only times that were on offer: working hours, no time off, on the quarter hour, at least 2 hours
  and at most 60 days ahead, with a stylist who does that service.
- 09:00 is 09:00 on the days when the clocks change.
- One reminder for each booking and time, also when two processes send at once.
- Price, status, end and salon's note are never taken from the public form.
- Opening a link changes nothing. A link has one booking and never a list.
- Whether somebody may see or change a booking is asked each time, and once more under the lock.
- What a customer decides about is what they saw. If the salon changed it meanwhile, they look again.
- Another email address or account on a booking stops every link from before.

## Must never show

- Who else has booked, email addresses, phone numbers, why somebody is off, the salon's notes.
- Services and stylists that aren't on the website.

## Look

A hair salon with its own head. The blue of the jar that combs stand in, and one comb: the front page
draws the free quarter hours of a day as its teeth.

## Not now

Payment and deposits, SMS, making an account on the website, more languages, two services in one visit, a stylist
who works on two people while colour takes, repeating bookings.
