# Patterns

`references/walkthrough.md` has the basic one: list, page, form, status, dashboard. These go on top.

## What each kind of site needs

The directory, the event and the rentals are complete sites, with tests, in
<https://github.com/vvangelovski/frontroom/tree/main/examples>.

| Site | Records | What strangers do | What's hard |
| --- | --- | --- | --- |
| Courses | course, student, enrolment | enrol | a full course, drafts |
| Directory | place, kind | search, send a place in | review, owners who edit only their own |
| Event | room, session, speaker, ticket | reserve a ticket | the last ticket, changes on the day |
| Rentals | home, guest, booking | search by days, ask for a stay | overlaps, prices, what stays private |

## Search and filters

`filter_class` is a plain `forms.Form` with every field `required=False`; `filter_records` gets its cleaned data.
A search that isn't valid shows everything, with the error beside the field. Give numbers a maximum
and text a `max_length`. Use `to_field_name="slug"` for a choice, so the address reads well.

To search through a many-to-many field, use a subquery. A join shows records twice:

```python
Q(name__icontains=word) | Q(pk__in=Place.objects.filter(kinds__name__icontains=word))
```

The page shows every record that's found. That's fine for a few hundred. With 10,000, "everything" was a page of 1.6 MB that
took a second, and anybody can ask for it. The directory example shows pages of 25, with links between them: copy `PageField`,
`get_page()` and the `<nav>` of its template. If nobody looks further, show the first hundred, and say that there are more:

```python
def get_context(self, value, parent_context=None):
    context = super().get_context(value, parent_context)
    # Not in filter_records: a search that isn't valid doesn't get there.
    context["records"] = context["records"][:100]
    return context
```

## Two on a page, and layouts

A data block works inside a `StructBlock`, `StreamBlock` or `ListBlock`, and more than once on a page. Around each,
the layout has `<section id="{% block_anchor child %}">{% include_block child %}</section>` (`{% load frontroom %}`). Use
`fields.html` and `{% query %}` for the search, never `request.GET`: with two searches the names get the id of the
block in front. A layout that some people don't see needs `accepts_block()` on the page. All of it:
<https://github.com/vvangelovski/frontroom/blob/main/docs/blocks.md>.

## Strangers send, staff publish

The model has `submitted`, `published` and `hidden`, default `submitted` and `editable=False`. The form saves
without a status. "Publish" is an object action with its own permission. The email address of the
sender is a field for staff that no template shows. For an entry whose address contains its name, add a few
random letters to the slug: two people send the same name.

## Owners edit their own

`frontroom.admin.OwnedAdmin` limits lists, pages, search and foreign keys to the user's own records:

```python
class PlaceAdmin(OwnedAdmin, admin.ModelAdmin):
    owner_path = "owner"  # or "home__owner" for something that hangs from it
    sees_all = "places.publish_place"  # these people see everything
```

Take away the fields that aren't theirs in `get_fieldsets`, and the slug in
`get_prepopulated_fields`. Test by posting those fields as an owner: they must not change.

It limits foreign keys only to models that have an `OwnedAdmin` too. Many-to-many fields, inlines, filters
beside the list and the owner of a new record are up to you:
<https://github.com/vvangelovski/frontroom/blob/main/docs/owners.md>.

## A map

A block or view passes `places`, a list of dicts with `lat`, `lng`, `title`, `note` and `url`; the template has
`{% include "frontroom/map.html" with map_id="..." %}`. Leaflet comes with the package. The tiles are OpenStreetMap's
unless `FRONTROOM["TILES"]` says otherwise. The same places have to be in a list too, for those who can't use the
map. Without GeoDjango, staff type the two coordinates.

## The last one of something

Raise `ValidationError` in `save()` to show it in the form, or go to another page:

```python
@transaction.atomic
def save(self):
    kind = TicketKind.objects.select_for_update().get(pk=self.cleaned_data["kind"].pk)
    if TicketKind.objects.with_left().get(pk=kind.pk).left < 1:
        return None
    return super().save()


def get_success_url(self, ticket):
    return ticket.get_absolute_url() if ticket else reverse("sold_out")
```

Lock the parent, count again, then save. SQLite ignores `select_for_update()`, so a new site opens
transactions with `IMMEDIATE`, which has the same effect. Count reserved ones as taken, and
decide in the spec when an unpaid one is free again.

## Bookings by night

- A stay takes the nights from arrival up to, but not including, departure. Two stays overlap when
  `a.arrival < b.departure and b.arrival < a.departure`. Test arriving on the day others leave.
- Limit the days before calculating anything: not in the past, not over a year ahead, not over 28 nights.
  A price summed night by night for the year 9999 keeps the server busy.
- Price and home are set in `save()`, not taken from the form. Lock the home and look for overlaps again.
- Requests block the calendar until somebody refuses them. Say so in the spec, or let them run out.
- On PostgreSQL, an exclusion constraint on the date range is the strongest rule.

A form that belongs to one record (this home) goes in its own view instead of a block, with `too_many(request)`,
status 422 for errors and a redirect after saving.

## A page for one request

People come back to see the answer. With a random `code` on the model, that's the address. With a model that
you may not change, sign its number: `signing.dumps(pk, salt=...)`, and 404 for `BadSignature`. Either way
`never_cache`, `noindex`, and `same-origin` for the referrer: with `no-referrer`, a form on the page gets a 403. Whoever has the address sees the page, so it shows no more than
needed.

## Parts that update by themselves

Set `live = 15` in the block's `Meta`, and in its template
`<div id="places-{{ block_id }}"{% if live %} data-live="{{ live }}"{% endif %}>`. `frontroom/live.js` fetches the page
every 15 seconds, once for all parts that are due, and swaps them. Outside a block, write `data-live="15"`.

- Put what changes in the part, and the form, its errors and the search beside it. Then nobody loses what
  they typed when the last place goes. A part that somebody has filled in isn't updated any more.
- Keep full records in `get_records` and mark them as full. Otherwise the one that somebody chose is gone.
- The number on the page reserves nothing. Check again while saving, as above.
- No `aria-live` or `role="status"` on the part: the script says each change once.
- For more than a few hundred people at once, cache the page for a few seconds.

## A timetable

A CSS grid: one row for each 15 minutes, one column for each room, sessions placed by `--at`, `--rows`
and `--column` from the block's `get_context`. Put the time and room into each session as text too: on a phone
the grid becomes a list.
