# Data blocks: layouts, searches, forms and maps

For developers with a site that has Frontroom, from [the tutorial](tutorial.md) or
[the guide for an existing site](existing-site.md). Most changes go into `website/blocks.py`, `website/forms.py` and the block's template. After each,
`python manage.py check` finds a missing mixin, and a look at the page shows the rest.

A data block shows records on a Wagtail page, with a search and a form if you want them. Editors can put it
on a page more than once, also inside your own layouts, and each one keeps its own search, errors and
confirmation.

The code here is from [a small site](../tests/courses_site) that our tests run.

## The smallest one

```python
class PlacesBlock(DataBlock):
    heading = blocks.CharBlock(default="Places")

    def get_records(self, value, request):
        return Place.objects.filter(status="published")

    class Meta:
        template = "website/blocks/places.html"
```

This is only the block. `DataBlock` comes from `frontroom.datablocks` and `blocks` from `wagtail`, and `Place` is a model of yours. The template
gets the places as `records`. The model of the page has `DataPageMixin` before `Page`, and `frontroom/page.html` as its template.
[The tutorial](tutorial.md) has a block with all files around it.

## In a layout

Put the block in a stream, a list or a field of a `StructBlock`, at any depth:

`website/blocks.py`

```python
class TwoColumnsBlock(blocks.StructBlock):
    """Two streams beside each other: editors can put anything in them."""

    members_only = blocks.BooleanBlock(required=False)
    left = ColumnBlock(required=False)
    right = ColumnBlock(required=False)

    class Meta:
        template = "website/blocks/two_columns.html"
```

The template gives each block an element with an id. `{% block_anchor %}` knows which one:

`website/templates/website/blocks/two_columns.html`

```html
  <div>{% for child in value.left %}<section id="{% block_anchor child %}">{% include_block child %}</section>{% endfor %}</div>
```

It takes a field of a `StructBlock` too:

`website/templates/website/blocks/pair.html`

```html
<section id="{% block_anchor value.first %}">{% include_block value.first %}</section>
```

Nothing has to be passed on. The template of the data block gets the right `block_id`, wherever it is.

**What the id is.** It's the id that Wagtail stores with the nearest item of a stream or a list, so it stays
the same when editors move the block. For a block in a field, the name of the field follows, such as
`3f2a….first`. Renaming that field changes it.

**What has no id that lasts:**

- Items of a `ListBlock` that were saved before Wagtail gave them ids, until the page is saved again.
- Blocks that a command stores as raw JSON without ids. Give them as `("courses", {…})` instead.
- Data blocks inside a `TypedTableBlock`.

Those show their records, but don't take a form.

**A layout that not everyone sees** has to refuse forms as well, because anyone can send one:

`website/models.py`

```python
    def accepts_block(self, placed, request):
        members_only = any(value.get("members_only") for value in placed.parents)
        return request.user.is_authenticated or not members_only
```

A form for a block that's gone, refused or on the page twice with one id saves nothing. The page is shown as
if nothing was sent, since the field `block` may belong to a form of yours.

## Several searches on a page

Write the search as if it were the only one:

`website/templates/website/blocks/courses.html`

```html
<form class="filters" action="#block-{{ block_id }}">
  {% include "frontroom/fields.html" with form=filters %}
  <button>Search</button>
</form>
```

- As long as no other search on the page has a field with the same name, the address is short: `?q=pottery`.
- Otherwise the id of the block comes first: `?3f2a…-q=pottery`.
- The full name always works, and wins from the short one. A short name that could be for several searches is
  ignored.
- `fields.html` adds hidden fields with the other searches, because a browser replaces the whole query. If you
  write the fields yourself, add these too:
  `{% for name, value in filters.kept_searches %}<input type="hidden" name="{{ name }}" value="{{ value }}">{% endfor %}`
- `{% query q="" %}` makes a link that changes only the search of this block. In Python, use
  `filters.cleaned_data`, and don't read `request.GET` yourself.

A link such as `?course=pottery` fills in the form, if only one form on the page has that field. For one of
several, write `?3f2a…-form-course=pottery`. It's a convenience: what may be sent is decided by `get_records`,
not by the address or the search.

Fields that a form adds in `__init__` work in the block itself, but we can't see them from another one. Declare
them on the class if two searches share a page.

<a id="more-records-than-fit-on-a-page"></a>

## Pagination

The template shows all that `get_records` gives it. That's fine for a few hundred, but anybody can ask for everything.
[The directory](../examples/directory/website/blocks.py) shows 25 at a time, with Django's `Paginator`. To do the same:

- Make the number a field of your `filter_class`. Then it's kept like a search: `?page=2`, or `?3f2a…-page=2` beside
  another list. Leave it out of the form on the page, so that a new search begins at the first one.
- Cut in `get_context`, not in `filter_records`: a search that isn't valid doesn't get there.
- Order by something that no two records share, such as `order_by("name", "pk")`. Otherwise one can be on two pages, and
  another on none.
- Give the map and anything else in the page the same 25.
- Links with `{% query page=2 %}` keep the search, the other lists and the rest of the address.

<a id="your-own-way-to-send-something-in"></a>

## Custom form handling

This block enrols people through a function of the application that knows nothing about forms, and shows a
receipt. The form gets what this visitor may choose as `records`:

`website/forms.py`

```python
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = self.records

    def save(self):
        data = self.cleaned_data
        try:
            return enrol(data["course"], data["name"], data["email"])
        except CourseFull:
            raise ValidationError({"course": "The last place has just gone."}) from None


class ReceiptForm(EnrolmentForm):
    def get_success_url(self, enrolment):
        return reverse("receipt", args=[enrolment.code])
```

`website/blocks.py`

```python
class ReceiptCoursesBlock(CoursesBlock):
    class Meta:
        form_class = ReceiptForm
```

A `ValidationError` from `save()` becomes an error in the form that was sent, with everything the visitor typed
still there. Any other exception goes on, so you hear about it. Frontroom opens no transaction: that's up to
the function that saves.

`courses/services.py`

```python
@transaction.atomic
def enrol(course, name, email):
    """Also used by staff and by imports, so it knows nothing of forms."""
    enrolment = Enrolment.objects.create(course=course, name=name, email=email)
    locked = Course.objects.select_for_update().get(pk=course.pk)
    if locked.enrolments.count() > locked.places:
        raise CourseFull  # Takes back the enrolment too.
    return enrolment
```

## Maps

`frontroom/map.html` shows places on a map with Leaflet, which comes with the package. It's [experimental](compatibility.md#templates).
[The directory](../examples/directory) has a complete one. In short:

1. In the block's `get_context`, set `places` to a list of dicts with `lat`, `lng`, `title`, `note` and `url`, as in
   [its block](../examples/directory/website/blocks.py).
2. In the block's template, give the map an id of its own:

   ```html
   {% with map_id="map-"|add:block_id %}{% include "frontroom/map.html" %}{% endwith %}
   ```

Show the same places in a list too, for people who can't use the map. `places` goes to the browser as it is, so put in it only what visitors may see.
Frontroom doesn't look up coordinates.

The pictures of the map come from OpenStreetMap's own servers, which aren't for busy sites and see your visitors' addresses.
[`TILES` and `TILES_CREDIT`](compatibility.md#settings) name another provider.

## What you can override

`request` is `None` when a block is shown without one, except in `serve()` and what it calls.

| On the block | Returns | For |
| --- | --- | --- |
| `get_records(value, request)` | A queryset, or anything your template shows | What this visitor may see and choose |
| `filter_records(records, filters)` | The same, narrowed | `filters` is the cleaned data. Not called for a search that isn't valid |
| `get_form(value, request, data=None, files=None)` | A form, or `None` to take nothing | A form that needs more than `records` |
| `get_context(value, parent_context=None)` | The context | More for the template. Call `super()` first |

| On the form | Returns | For |
| --- | --- | --- |
| `save()` | What was saved | Saving, in a transaction of yours. `ValidationError` for what the visitor can correct |
| `get_success_url(saved)` | An address | Another page than this one. The searches aren't added to it |

| On the page | Returns | For |
| --- | --- | --- |
| `accepts_block(placed, request)` | Whether it takes forms | Layouts that some people don't see. `placed` has `id`, `block`, `value` and `parents`, the values of the `StructBlock`s around it |
| `get_data_blocks()` | A list of those | Looking through the page. Not meant to be overridden |

## What changed for sites that exist

| What you have | Now |
| --- | --- |
| `?q=pottery` with one search on the page | The same |
| `?q=pottery` with two searches that have a `q` | Was used by both, now by neither |
| `?course=bread` for one form | The same |
| `?sent=…` and `#block-…` of a block straight on the page | The same |
| A template that passes `block_id=block.id` | The same. No longer needed with `DataPageMixin` |
| `get_records`, `filter_records`, `get_form`, `save`, `get_success_url` | The same arguments |
| The address after sending a form | Also has the searches |
| `ValidationError` from `save()` | Was a server error, now an error in the form |
| A template that reads `request.GET.q` | Works while names are short. For two on a page, use `filters` |
| The ids of a form's fields | End in the id of the block instead of a number that changed each time |
| `find_data_block(block_id)` | Finds blocks in layouts too. Returns the `id`, `block`, `value` and `parents` |
| A search with fields of your own markup | Add `kept_searches`, as above, if there's another search on the page |

A part that updates by itself changes only the element with its own id. Still put no form inside one: a part
that somebody has filled in isn't updated any more. [Live parts beside a form](live.md) shows how it's done.

## Next

[Live parts beside a form](live.md), [your own markup, rules and look](extending.md), or [every name that's meant for your code](compatibility.md).
