# Something of their own, on a page

Somebody books an appointment, and comes back later to see it, move it or cancel it. An editor decides where on the website that is, and
your code decides who sees what.

For developers with [a data block that works](blocks.md). **This is an experiment.** The names can change, two examples use them, and no real
site has yet.

- [A small example](#a-small-example)
- [What the package does, and what's up to you](#what-the-package-does-and-whats-up-to-you)
- [Try it with two windows](#try-it-with-two-windows)
- [Who can do what](#who-can-do-what)
- [The life of a private link](#the-life-of-a-private-link)
- [Things that people can do](#things-that-people-can-do)
- [What the examples have in common](#what-the-examples-have-in-common), and why so little is in the package

## A small example

A signed-in visitor sees the courses they're in. The code is from [a small site](../tests/courses_site) that our tests run.

**1. Say what's shown**, value by value, and to whom:

`website/blocks.py`

```python
def shown(enrolment):
    """All that somebody sees of their own place. What isn't named here can't get on the page."""
    return {"course": enrolment.course.name, "name": enrolment.name}


class OwnPlacesBlock(PrivateDataBlock):
    heading = blocks.CharBlock(default="Your courses")

    def get_own(self, value, request):
        if not request.user.is_authenticated:
            return None
        mine = Enrolment.objects.filter(account=request.user).select_related("course")
        return [shown(enrolment) for enrolment in mine.order_by("pk")]

    def get_sample(self, value):
        return [{"course": "Pottery", "name": "A visitor"}]

    class Meta:
        template = "website/blocks/own_places.html"
        live = 20
```

`PrivateDataBlock` is in `frontroom.private`. `get_own` takes the place of `get_records`. Give it plain values, not the records: a template
that gets a record can also show the salon's own note about it.

**2. Show it.** The element with `data-live` keeps up to date, as [live parts](live.md) do, and each look asks `get_own` again:

`website/templates/website/blocks/own_places.html`

```html
<h2>{{ value.heading }}</h2>
{% if is_sample %}<p>An example. Each visitor sees their own.</p>{% endif %}
<ul id="places-{{ block_id }}"{% if live %} data-live="{{ live }}"{% endif %}>
  {% for place in records %}
  <li>{{ place.course }}, for {{ place.name }}</li>
  {% empty %}
  <li>Nothing yet, or you’re not signed in.</li>
  {% endfor %}
</ul>
```

**3. Give the page `PrivatePageMixin`** where it would have `DataPageMixin`, first in its bases:

`website/models.py`

```python
class OwnPage(PrivatePageMixin, Page):
    body = StreamField(
```

Then `makemigrations` and `migrate`, and an editor can place it.

**Whose it is** has to be a fact in your data, such as a foreign key to the account. Don't compare the email of the account with the one in the
form: anyone can type any address into either.

## What the package does, and what's up to you

| `frontroom.private` | Your code |
| --- | --- |
| Editors see `get_sample` in the preview. `get_own` isn't called there, not even for an editor who has records of their own | Whose a record is, on which website, and for how long |
| The page is sent with `Cache-Control: private, no-store` and `Referrer-Policy: same-origin`, if it has such a block | Which values are shown |
| A page without the mixin raises `ImproperlyConfigured`, instead of ending up in a shared cache one day | Accounts, private links, and what happens when they end |
| | What people can do, the rules for it, emails and logs |

A page that has the mixin but no such block is sent as before, so it can still be cached.

**A cache in front that ignores `Cache-Control`** also ignores this. Leave these pages out of it by their address.

### What editors do

They put the block on a page or in a layout, write the headings and the help text, and choose from the layouts that you offer. The salon has
two, *Forms under the details* and *Forms beside the details*. They can't name a model, add a value, change who sees it or add an action: there's
no field for that. What Wagtail stores is only what they typed, so publishing or copying a page copies nobody's data.

## Try it with two windows

The salon has all of it. [Set it up](../examples/salon/README.md#run-it) with an empty database, and leave `runserver` running: that's
where it prints its emails. Nothing is sent. The password is `example` for everyone.

| | Where | Do this | What you see |
| --- | --- | --- | --- |
| 1 | Window A | Open <http://localhost:8000/your-visits/>, follow *Sign in*, as `nora` | Nora's next appointment, and a list of two |
| 2 | Private window B | The same, as `tomas` | One appointment. Nothing of Nora's |
| 3 | B | Put the number from A's address behind `?booking=` | *There's nothing to show here* |
| 4 | A | Choose another time under *Move it*, and press *Move it here* | The new time, *Moved* in the history, and an email in the terminal |
| 5 | A third window | Open `/data/` as `desk`, and cancel Nora's appointment | A shows *Cancelled* within five seconds, without a reload |
| 6 | B | Sign out. Open the link from Nora's last email | That one appointment. There's no list |
| 7 | As `desk` | Open that booking and press *Stop private links* | B shows nothing any more. The link leads to a page that sends a new one |

[The restaurant](../examples/restaurant/README.md#try-it-with-two-windows) needs no account: order something as a guest, then open *How it
works* on the same phone. *What you ordered* is at the end, and follows the kitchen.

## Who can do what

In the salon:

| | Their own | Somebody else's | The list | Move or cancel | Stop a link |
| --- | --- | --- | --- | --- | --- |
| Customer with an account | yes | no | their own | theirs, until 3 hours before | no |
| Somebody with a private link | the one it's for | no | no | that one, until 3 hours before | no |
| Somebody with an address `/bookings/CODE/` from before | that one | no | no | that one, until 3 hours before | no |
| Anyone else | no | no | no | no | no |
| Front desk | | all | in Backroom | any | yes |
| A stylist | | their own day | in Backroom | no, only *arrived*, *done* and *didn't come* | no |
| An editor | made-up values | no | no | no | no |

In the restaurant:

| | The page of an order | The block with their orders | Change it |
| --- | --- | --- | --- |
| The browser that ordered | yes | those of the last day | no |
| Anyone with the address of the order | yes, without name and phone number | no | no |
| Kitchen, waiters and managers | | | theirs, on their own screens |

A project with several Wagtail sites has one more rule in the salon: a booking belongs to the website where it was made, and the others don't know
it. One without a website, such as from the front desk, belongs to the main one.

## The life of a private link

A link is for people without an account. This is how [the salon](../examples/salon/salon/access.py) does it, and it's the salon's code.

| When | What happens |
| --- | --- |
| Booked, moved, reminded or asked for | An email with a new link. Its secret has 192 random bits, and the database has only the SHA-256 of it |
| Opened | It's traded for a place in the session, and the browser goes on to `/your-visits/?booking=12`. **Nothing else happens**: moving and cancelling are forms with a CSRF token. It can be opened again, because programs that check emails open links before people do |
| At each look, and at each press of a button | The database is asked whether it's still valid. The second time under the lock |
| One day after the appointment | It ends |
| The appointment is cancelled | The link still shows it, with nothing left to do. It ends as it would have |
| The email or the account of the booking changes | All links stop, and the address from before gets another code. If the front desk changed the email, the new one gets a link |
| Staff press *Stop private links* | The same, at once, also for pages that are open |
| Opened when it's too late, stopped, or unknown | One answer for all three, and a form that sends a new link. That form answers the same whether we know the address or not |

The number in `?booking=12` isn't a secret and opens nothing.

**Where the secret can still end up.** It's in the address once, so it can be in the log of whatever is in front of Django. The salon hides
it in [Django's own log](../examples/salon/website/apps.py), and sends `Referrer-Policy: no-referrer`. For nginx, Caddy, a proxy or a service for error reports, you have
to do that yourself: leave `/appointment/link/` out.

Two records are kept apart. `Event` is the history for the customer. `Booking.save()` writes it, and a booking from before has none, because
nothing is guessed from the status. `AccessEntry` is the salon's own: who came in, was refused or changed something, without names, addresses
or secrets.

## Things that people can do

Also a recipe, because only one of the examples has any.

**The function that staff use decides.** The form only calls it and puts the answer into words. From
the page it gets two things more: what the customer was looking at, and whether they may still do it. Both are asked under the lock.

From [`salon/booking.py`](../examples/salon/salon/booking.py):

```python
    fresh = Booking.objects.select_for_update().get(pk=booking.pk)
    if may and not may(fresh):
        raise NotTheirs
    if not can_change(fresh):
        raise TooLate
    if seen is not None and seen != fresh.seen:
        raise Changed
    return fresh
```

So if the salon moves it while somebody is choosing a time, they're told to look again. A second press on *Cancel* changes nothing and
sends no second email.

**What can be done is a list in the code.** The page sends a name, and `get_form` looks it up. Another name is nothing:

From [`website/forms.py`](../examples/salon/website/forms.py):

```python
ACTIONS = {form.name: form for form in [MoveForm, CancelForm]}
```

From [`website/blocks.py`](../examples/salon/website/blocks.py):

```python
        form_class = data and ACTIONS.get(data.get("action"))
        visit = form_class and access.find(request)
        return self.make_form(form_class, visit, data["block"], request, data) if visit else None
```

### To approve or refuse something

It's the same. A quote that a customer accepts or turns down has two forms in `ACTIONS`, and two functions such as `accept(quote, seen, may)` and
`refuse(quote, reason, seen, may)`. Each locks the quote, looks whether it still waits for an answer, and writes down who gave it. `seen`
matters more here than for an appointment, because it has to contain the price: nobody may accept a price that they didn't see. For several
steps in a row, or several people who have to agree, use something made for that.

Never put the answer in the link, as in *press here to approve*. Programs that check emails would approve it.

### Files

None of the examples has a file for a customer, so nothing here was tried. A download needs a view of its own that asks the same question as the
page, at each request, before it sends the file with `Cache-Control: private, no-store`. A file in `MEDIA_ROOT` has an address that works for
everyone. If a storage service sends it, make an address that ends after a minute, after asking.

## What the examples have in common

| | [Restaurant](../examples/restaurant/website/views.py) | [Salon](../examples/salon/website/views.py) | [Shop](../examples/shop/website/views.py) |
| --- | --- | --- | --- |
| How a visitor came back before | `/orders/CODE/` | `/bookings/CODE/` | the address of the order, with a code |
| Accounts for customers before | no | no | no |
| History, links that end or can be stopped | no | no. **Now it has them** | no |
| What they can do | nothing, only staff can | move and cancel | cancel, while it waits for a batch |
| Decided by | [`dining/service.py`](../examples/restaurant/dining/service.py) | [`salon/booking.py`](../examples/salon/salon/booking.py) | [`shop/orders.py`](../examples/shop/shop/orders.py) |

**The same in all three:** a code that can't be guessed leads to one record, the page shows the status as it's stored, and one function decides
under a lock.

**What has to stay in each:** the rule itself. In the salon it's three hours before the start and one customer at a time. In the restaurant the
kitchen has the order, and a guest can't take it back. In the shop there's money to pay back.

### Two that use it

Both have a function that names what's shown, and both give it to `PrivateDataBlock`. All that differs is whose it is. For the
restaurant that's this browser, and for the salon it's an account or a link:

From [the restaurant](../examples/restaurant/website/blocks.py):

```python
        owner = request.session.get("guest", "")
        if not owner:
            return []
        since = timezone.now() - timedelta(days=1)
        found = Order.objects.filter(owner=owner, created__gt=since).with_total()
        found = found.select_related("branch").prefetch_related("lines").order_by("-created")
        return [shown(order) for order in found[:10]]
```

From [the salon](../examples/salon/website/blocks.py):

```python
        if visit := access.find(request):
            access.note_visit(request, visit)
            return shown(visit.booking)
        return None
```

A block in the package that did more would need settings for the owner, the website, the age, the values and the log, and each would be
harder to read than these lines. A mistake in a setting would show somebody else's data. So the package has only what both need, and what goes wrong
without a word if it's forgotten: the preview and the headers. A block can't set headers itself.

Links, actions and history stay in the salon until a second site needs them. **The details aren't a shared template either**: an order has lines and
a total, an appointment has a stylist and a time.

## Migrations, and back again

The package has none. The examples do:

| | What it adds | Back again |
| --- | --- | --- |
| `salon.0002` | `customer` and `site` on a booking, empty for those that are there, and tables for events, links and access | `migrate salon 0001` **deletes** history, links and the log. Emails that were sent then have links that don't work. The bookings and their old addresses stay |
| `website` in the salon and the restaurant | Nothing in the database, only the blocks that Wagtail knows | Take the blocks off the pages first, as in [Taking it out again](existing-site.md#take-it-out-again) |

## What it doesn't do

- The salon's old addresses, `/bookings/CODE/`, go on working for as long as the booking is there, or until staff stop them. A new site
  shouldn't have them.
- Emails go out while the visitor waits. So the form for a new link takes a little longer for an address that we know. A queue
  would hide that.
- Customers of the salon can move to another time of the same stylist here. Another stylist is on the old page.
- Nobody can make an account on the website. The seeds make two.
- When staff cancel, the status changes on an open page. The forms stay until they're sent, and are refused then.
- Nobody has tried it with a screen reader, a phone in the hand, or a proxy in front.

## Next

[Live parts](live.md), [the public API](compatibility.md#something-of-their-own), or back to [all documentation](README.md).
