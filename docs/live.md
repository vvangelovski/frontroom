# Live parts beside a form

Somebody is filling in your form when another visitor takes the last place. The count changes to zero, the
cursor stays where it was, and they choose another course without typing anything again.

For developers who have a data block with a form. It assumes the block from [the guide to those](blocks.md), and changes that block, its template
and the base template. No model changes.

That takes no JavaScript of your own. The rule is: **what changes and what people fill in are in different
elements**. This guide adds it to one page of a Wagtail site that exists. The code is from
[a small site](../tests/courses_site) that our tests run, also in a browser.

## What you have

A page with a base template of your own, a form, and a function that saves:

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

None of that changes. The function stays the only one that says who gets the last place. A number on a page
is news, never a reservation.

## Add it

**1. Install frontroom**, as in [the guide for a site that you have](existing-site.md#add-it): the apps in
`INSTALLED_APPS`, yours first, and the rule in your styles that hides the field for programs. Nothing in `urls.py` has
to change for this.

**2. Load the script** in the `<head>` of your base template. A site that extends `frontroom/base.html` has it.

`website/templates/website/school_base.html`

```html
  <script src="{% static 'frontroom/live.js' %}" defer></script>
```

**3. Say what's shown**, and how many seconds are between two looks:

`website/blocks.py`

```python
class SeatsBlock(CoursesBlock):
    """Shows how many places are left, and keeps that up to date."""

    def get_records(self, value, request):
        left = F("places") - Count("enrolments", distinct=True, output_field=IntegerField())
        return super().get_records(value, request).annotate(left=left).order_by("name")

    class Meta:
        template = "website/blocks/seats.html"
        live = 20
```

`CoursesBlock` is an ordinary data block with a search and a form, as in [the guide to those](blocks.md). Records
that are full stay in `get_records`. Otherwise the course that somebody has chosen would be gone from the
form after an error.

**4. Put the numbers in an element of their own**, beside the form:

`website/templates/website/blocks/seats.html`

```html
<div id="availability-{{ block_id }}"{% if live %} data-live="{{ live }}"{% endif %}>
  {% include "courses/availability.html" with courses=form.records %}
</div>
{% include "frontroom/form.html" with title="Enrol" button="Enrol" %}
```

`form.records` is everything that can be chosen, also what the search leaves out. `live` is empty in Wagtail's
preview and for a block without [an id that lasts](blocks.md#in-a-layout): those show the numbers and don't look
for changes.

**5. The page** gets `DataPageMixin`, and its template an element around each block:

`website/models.py`

```python
class SchoolPage(DataPageMixin, Page):
    """In a site with a look of its own, which doesn't use the base template of frontroom."""

    body = StreamField([("seats", SeatsBlock()), ("columns", TwoColumnsBlock())], blank=True)

    content_panels = [*Page.content_panels, FieldPanel("body")]
    template = "website/school_page.html"
```

`website/templates/website/school_page.html`

```html
{% for block in page.body %}
<section id="block-{{ block.id }}">{% include_block block %}</section>
{% endfor %}
```

**6. Say no in a way that helps.** Between two looks, somebody can still send a form for a place that's gone:

`website/forms.py`

```python
        try:
            return enrol(data["course"], data["name"], data["email"])
        except CourseFull:
            raise ValidationError({"course": "The last place has just gone."}) from None
```

They get the page again with status 422, everything they typed, and the error at the course. Without
JavaScript this is all there is, and it's enough.

## A second one on the page

Editors add it in Wagtail, also inside a layout. Each has its own ids, search, form and errors, and one look
at the page is for all of them. Nothing to write. [Several searches on a page](blocks.md#several-searches-on-a-page)
says what happens to the address.

## Other words for the numbers

`courses/availability.html` comes from the app `courses`. An app that's above it in `INSTALLED_APPS` can have a
file with the same name, and that one is used:

`website/templates/courses/availability.html`

```html
<ul class="seats">
  {% for course in courses %}
  <li>{{ course }}: {% if course.left > 0 %}{{ course.left }} left{% else %}<strong>full, choose another one</strong>{% endif %}</li>
  {% endfor %}
</ul>
```

Say what to do as well as what's wrong. Never choose another one for them.

## What can be in a live part

| In it | Beside it |
| --- | --- |
| Numbers, statuses, lists of records, times | Forms, searches, and anything else that people fill in |
| Links | Errors, and the confirmation after sending |
| | Hidden fields and uploads |
| | Notes that an editor or a teacher is writing |

If a form ends up in one anyway, the script leaves the part alone from when somebody fills in something until
the page is loaded again. A part with the focus in it, such as on a link, waits until the focus has left. The
other parts go on.

## What the script does

- It gets the page's own address again, with the search in it, and takes each part by its id. An id has to
  be on the page once.
- One request is for all the parts that are due. Two with 5 and 20 seconds make one request every 5 seconds,
  and the slow one changes every 20. The shortest interval is a second.
- There's one request at a time. After a slow answer it goes on with the next look, not with those it missed.
- In a tab that's hidden it stops. It looks once when somebody comes back.
- Without an answer that it can use, the last numbers stay, with a note that they may be out of date. After
  30 seconds it stops waiting.
- If the server sends it elsewhere, answers 401 or 403, or leaves the part out, the part is emptied, with a
  link to load the page again. That's what happens when somebody's login ends. It does this for live
  parts only: what's private elsewhere on the page stays until it's loaded again.
- A change is said once to people who use a screen reader, for the whole page. Don't add `aria-live` or `role="status"` to
  a part, or they hear it twice.
- What has the focus stays at its place on the screen when something above it grows.

Each look costs the server a whole page. With 300 people on it and `live = 20`, that's 15 pages a second.
Take a longer interval, or cache the page for a few seconds.

Style the note after a part with `.live-note`. It's a `<p>`, so put the part where one may follow, not in a table
or a list.

## Try it

To see that yours works, open the page in two windows. Take the last place in one. In the other, begin to fill in the form, and wait for the interval: the
number changes, and your text stays.

Our own test of that needs a checkout of the repository. From its root:

```sh
pip install -e . playwright && playwright install chromium
cd tests/courses_site
python manage.py test website.test_browser
```

`test_the_last_place_goes_while_somebody_types` is the story from the top.

## Next

[What happens to a site with many open pages](../lab/README.md#what-we-saw), or [what's supported and what's an experiment](compatibility.md#live-parts).
