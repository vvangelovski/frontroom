# Extending Frontroom in your own project

For developers with [a data block that works](existing-site.md), who want other markup, other rules or other work for staff. Everything here is
code of your own project, with names from [the public API](compatibility.md). Nothing in Frontroom is changed or copied.

The code is from [small sites](../tests/hosts/README.md) that our tests take from start to finish, on SQLite and PostgreSQL.

## What goes where

| I want | It's | Do this | Example |
| --- | --- | --- | --- |
| Other markup for lists and forms | Supported | [A template of your own](#your-own-markup) | [layouts](../tests/hosts/layouts/block/talks/templates/talks/blocks/talks.html) |
| Other steps when a form is sent | Supported | [`save()` and `get_success_url()`](blocks.md#custom-form-handling) | [courses](../tests/courses_site/website/forms.py) |
| The rules that I have already | Supported | [Call your function from `save()`](#the-rules-that-you-have) | [layouts](../tests/hosts/layouts/block/talks/forms.py) |
| A search, and a long list in pages | Supported. The pages are your code | [`filter_class` and `get_context`](#a-search-and-pages) | [layouts](../tests/hosts/layouts/block/talks/blocks.py) |
| Numbers that stay up to date | Supported | [`live`, beside the form](#numbers-that-stay-up-to-date) | [layouts](../tests/hosts/layouts/block/talks/templates/talks/blocks/talks.html) |
| My own look | Supported | [Your styles, without ours](#your-own-look) | [layouts](../tests/hosts/layouts/block/school/static/css/school.css) |
| Staff who see only what's theirs | Supported for lists, pages and foreign keys. The rest is up to you | [`OwnedAdmin`, and what it leaves](#who-may-do-what) | [members](../tests/hosts/members/staff/talks/admin.py) |
| Several sites or languages in one project | Up to you | [Ask for it in `get_records`](#several-sites-and-languages) | [sites](../tests/hosts/sites/block/talks/blocks.py), [languages](../tests/hosts/languages/block/talks/blocks.py) |
| Every word in another language | Not possible yet | [A few sentences stay English](#words-that-stay-english) | |

## Your own markup

The `template` in the block's `Meta` is yours from the first line to the last. A form of your own needs four things: `method="post"`, the
token, the field `block`, and the errors.

From [the block's template](../tests/hosts/layouts/block/talks/templates/talks/blocks/talks.html):

```html
<form method="post" class="booking" id="block-{{ block_id }}-form" action="#block-{{ block_id }}-form" aria-label="Book: {{ value.heading }}">
  {% csrf_token %}<input type="hidden" name="block" value="{{ block_id }}">
  {% if form.errors %}<div role="alert">{{ form.non_field_errors }}Please look at what's marked.</div>{% endif %}
  {% for field in form %}
  <p class="field-{{ field.name }}">{{ field.label_tag }} {{ field }} {{ field.errors }}</p>
  {% endfor %}
  <button>Book</button>
</form>
```

- Go through all fields with `{% for field in form %}`, or the hidden trap for programs is missing. Its class `field-leave_empty` needs
  [the rule that hides it](existing-site.md#add-it).
- `{% if form %}` around it, if `get_form` can return `None`.
- A search with markup of your own needs [`kept_searches`](blocks.md#several-searches-on-a-page).
- In a layout, give the element around each block `id="{% block_anchor child %}"`.

Don't extend or copy `frontroom/form.html` to change a little: what's inside it is private, and a copy doesn't get our corrections.

## The rules that you have

There's one function that books a seat, and it knows nothing about forms or Frontroom:

From [`talks/services.py`](../tests/existing_site/talks/services.py):

```python
@transaction.atomic
def book(talk, name, email):
    """The only way to a seat, for the website and for anything else."""
    booking = Booking.objects.create(talk=talk, name=name, email=email)
    locked = Talk.objects.select_for_update().get(pk=talk.pk)
    if locked.bookings.count() > locked.seats:
        raise TalkFull  # Takes back the booking too.
    return booking
```

The form on the website calls it in `save()`, and says no with a `ValidationError`. Staff call the same one with an action:

From [`talks/admin.py`](../tests/hosts/layouts/host/talks/admin.py):

```python
    @admin.action(description="Book a seat for a caller", permissions=["book"])
    def book_for_a_caller(self, request, talks):
        """Somebody on the telephone. The same function as for the website, so the same last seat."""
        for talk in talks:
            try:
                book(talk, "Caller", request.user.email)
            except TalkFull:
                self.message_user(request, f"{talk} is full.", messages.ERROR)
            else:
                self.message_user(request, f"One seat for {talk}.")
```

On PostgreSQL, our test sends four forms and four of these actions for one seat at the same moment. One gets it, and seven hear that it's full.
**The lock is yours**: Frontroom opens no transaction and locks nothing. A form in the admin that adds a booking directly goes past your function too.

## A search, and pages

The number of the page is one more field of the search. Leave it out of the form on the page, so that a new search begins at the first one:

From [`talks/blocks.py`](../tests/hosts/layouts/block/talks/blocks.py):

```python
    def filter_records(self, records, filters):
        return records.filter(title__icontains=filters["q"])
```

From [`talks/blocks.py`](../tests/hosts/layouts/block/talks/blocks.py):

```python
    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        # Empty for a search that isn't valid, such as ?page=x.
        wanted = getattr(context["filters"], "cleaned_data", {}).get("page")
        # The last one for a number that's too high, such as in an old link.
        context["records"] = Paginator(context["records"], value["on_a_page"]).get_page(wanted)
        return context
```

`{% query page=2 %}` makes the links. Each block on the page has its own search and pages. [More about it](blocks.md#pagination).

The pages shorten the list, and not the choices in the form: those are all of `get_records`. With thousands of records a select is the
wrong field. Give the form another one, and look up what comes back in `self.records`, so that nobody can choose anything else.

## Numbers that stay up to date

`live = 20` in the block's `Meta`, `frontroom/live.js` in your base template, and an element for what changes. **The form stays beside that element, not in
it**, so nobody loses what they typed:

From [the block's template](../tests/hosts/layouts/block/talks/templates/talks/blocks/talks.html):

```html
<div id="seats-{{ block_id }}"{% if live %} data-live="{{ live }}"{% endif %}>
```

The number is news. Your function still decides when the form comes. [What the script does](live.md#what-the-script-does), also when there's no answer.

## Your own look

Leave `frontroom/site.css` out, and nothing of ours has a colour or a font on your pages. One of our examples does that, with cards, a layout
and a form of its own. We look at it in a browser at a width of 320 and of 1280 pixels, and use it with the keyboard only.

Check these after a change: a label for each field, `role="alert"` for errors, `role="status"` for the thanks, a frame around what has the focus, and an
element with the right id around each block.

If you do use `frontroom/base.html`, [`STYLES`](compatibility.md#settings) adds a file after ours.

## Who may do what

| Who | Limited by |
| --- | --- |
| Visitors | `get_records`. What it leaves out isn't shown. It's refused in the form too, if the form takes its choices from `self.records` |
| People with a login on the website | The same method. It gets `request`, so it can look at `request.user` |
| Layouts for some people only | [`accepts_block`](blocks.md#in-a-layout) on the page |
| Staff | Permissions of Django, and your `ModelAdmin`. Backroom asks the same methods as Django's admin |
| Staff who see only what's theirs | [`OwnedAdmin`](owners.md), for lists, pages, actions and foreign keys |

`OwnedAdmin` doesn't say who owns a new record, or who may give one away. That's two methods of yours:

From [`talks/admin.py`](../tests/hosts/members/staff/talks/admin.py):

```python
    def get_exclude(self, request, obj=None):
        return [] if self.may_see_all(request) else ["speaker"]
```

From [`talks/admin.py`](../tests/hosts/members/staff/talks/admin.py):

```python
    def save_model(self, request, talk, form, change):
        if not change and not self.may_see_all(request):
            talk.speaker = request.user
        super().save_model(request, talk, form, change)
```

It works with any `AUTH_USER_MODEL`: the example logs in with an email address and has no `username`. Your own `get_queryset`, permissions for an action,
`readonly_fields`, `get_urls` and a second `AdminSite` keep their rules in Backroom:
[an admin with all of those](../tests/hosts/desk/host/talks/admin.py).

Wagtail's menu item *Data* leads to the first admin site, `admin`, and only people with *staff status* see it. For a second one with rules of its
own, add a menu item with Wagtail's hook `register_admin_menu_item`.

## Several sites and languages

**Frontroom doesn't keep sites, customers or languages apart.** A block shows, searches and takes what `get_records` returns, on whichever site it is. So say it
there, in one method for lists and forms:

From [`talks/models.py`](../tests/hosts/both/host/talks/models.py):

```python
class TalkQuerySet(models.QuerySet):
    def public(self, request):
        site = Site.find_for_request(request) if request else None
        if not site:
            return self.none()
        return self.filter(is_public=True, site=site, language=get_language())
```

- `request` can be `None`. Then return nothing, and not everything.
- Write a test that asks for the other site's record, in the list, the search, the live part, the preview and with a form that somebody made by
  hand. [Ours](../tests/hosts/checks/sites.py) also has the opposite: without the filter, the other site's records are there.
- Staff see the records of all sites, unless your `ModelAdmin` says no.
- The limit for forms counts per address of the visitor, over all sites together.
- The heading, the button and the thanks can be fields of the block. Then whoever translates the page translates those too.

### Words that stay English

Django and Wagtail translate their own words. These are ours, and stay English:

| Words | What you can do |
| --- | --- |
| *Something needs correcting below.* and *Leave this empty* | Your own markup for the form. It goes through the fields, so it can write another label for that one |
| *That's a lot at once. Try again in ten minutes.* and *This couldn't be sent.* | Nothing with a public name. Few people ever see them |
| The notes of a live part that has no answer | Nothing, except leave `live` out |

## Next

[Every name that's meant for your code](compatibility.md), or [what our tests look at, and how to run them](../tests/hosts/README.md).
