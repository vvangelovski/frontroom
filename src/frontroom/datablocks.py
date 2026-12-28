"""
Data from the project's own models in a Wagtail page, declared in Python::

    class CourseListBlock(DataBlock):
        heading = blocks.CharBlock(default="Our courses")

        def get_records(self, value, request):
            return Course.objects.filter(status="published")

        class Meta:
            template = "website/blocks/courses.html"
            form_class = EnrolmentForm   # What visitors can send. Optional.
            filter_class = CourseFilter  # What they can narrow the list with. Optional.
            live = 20                    # Look for changes every 20 seconds. Optional.

The template gets ``records``, ``form``, ``filters``, ``block_id``, ``is_sent`` and ``live``. The model of the
page needs ``DataPageMixin``. A block can be on a page more than once, also inside the layouts of a
site: docs/blocks.md in the repository says how.
"""

from dataclasses import dataclass
from urllib.parse import urlencode

from django.core.exceptions import ValidationError
from django.http import HttpResponseRedirect, QueryDict
from wagtail import blocks
from wagtail.blocks.list_block import ListValue
from wagtail.blocks.stream_block import StreamValue
from wagtail.fields import StreamField

from .forms import too_many
from .queries import BlockQueries


@dataclass(frozen=True, eq=False)
class PlacedBlock:
    """A data block in its place on a page."""

    id: str | None  # None if it has no id yet that lasts until the next request.
    block: blocks.Block
    value: blocks.StructValue
    parents: tuple  # The values of the StructBlocks around it, the outermost first.


def find_placed(block, value, block_id, parents=()):
    """
    The id is the one that Wagtail stores with the nearest item of a stream or a list. Inside a
    StructBlock the names of the fields follow, such as "3f2a….right".
    """
    if isinstance(block, DataBlock):
        yield PlacedBlock(block_id, block, value, parents)
    if isinstance(value, StreamValue):
        for child in value:
            yield from find_placed(child.block, child.value, child.id, parents)
    elif isinstance(value, ListValue):
        for child in value.bound_blocks:
            # An item stored without an id has another ``child.id`` each time.
            yield from find_placed(child.block, child.value, child.original_id, parents)
    elif isinstance(value, blocks.StructValue):
        for name, child in value.bound_blocks.items():
            child_id = f"{block_id}.{name}" if block_id else None
            yield from find_placed(child.block, child.value, child_id, (*parents, value))


def get_queries(page, request):
    """Made once for each request, so that ``get_form`` can use it too."""
    queries = getattr(request, "block_queries", None)
    if queries is None or queries.page is not page:
        placed = page.get_data_blocks() if isinstance(page, DataPageMixin) else []
        queries = BlockQueries(page, placed, request.GET if request else QueryDict())
        if request:
            request.block_queries = queries
    return queries


class DataBlock(blocks.StructBlock):
    def get_records(self, value, request):
        """Only what the whole world may see. ``request`` can be None."""
        raise NotImplementedError

    def filter_records(self, records, filters):
        """``filters`` is the cleaned data of ``filter_class``."""
        return records

    def _get_placed(self, value, queries, block_id):
        """Where this is on the page that's being shown."""
        if found := queries.find(value):
            return found
        # The template shows a copy of the page's value, or this isn't on the page. An id that
        # comes from a layout around it isn't one of a data block, or is one of another kind.
        for found in queries.placed:
            if found.id and found.id == block_id:
                return found if found.block is self else PlacedBlock(None, self, value, ())
        return PlacedBlock(block_id, self, value, ())

    def get_form(self, value, request, data=None, files=None):
        form_class = getattr(self.meta, "form_class", None)
        if form_class is None:
            return None
        queries = getattr(request, "block_queries", None)
        placed = queries and queries.find(value)
        # A link such as ?course=bread fills in the form.
        initial = request.GET.dict() if request else None
        if placed:
            initial = queries.get_initial(placed)
        return form_class(
            data,
            files,
            initial=initial,
            records=self.get_records(value, request),
            # Two of these blocks can be on one page.
            auto_id=f"id_%s_{(placed and placed.id) or id(value)}",
        )

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        request = context.get("request")
        queries = get_queries(context.get("page"), request)
        placed = self._get_placed(value, queries, context.get("block_id"))
        block_id = placed.id
        records = self.get_records(value, request)
        filters = None
        if getattr(self.meta, "filter_class", None):
            filters = queries.get_filters(placed)
            if filters.is_valid():
                records = self.filter_records(records, filters.cleaned_data)
        sent = getattr(request, "sent_forms", {}).get(block_id)
        can_look = bool(block_id) and not getattr(request, "is_preview", False)
        context.update(
            block_id=block_id,
            records=records,
            filters=filters,
            form=sent or self.get_form(placed.value, request),
            is_sent=bool(block_id) and not sent and queries.query.get("sent") == block_id,
            # A part is found again by its id. The preview shows what isn't at this address.
            live=getattr(self.meta, "live", None) if can_look else None,
        )
        return context


class DataPageMixin:
    """For a page with data blocks. Takes the forms that visitors send from them."""

    def get_data_blocks(self):
        """Every data block on this page, also those inside other blocks."""
        return [
            placed
            for field in self._meta.get_fields()
            if isinstance(field, StreamField)
            for placed in find_placed(None, getattr(self, field.name), None)
        ]

    def find_data_block(self, block_id):
        """``None`` as well if there are two with this id, since only one of them was meant."""
        found = [placed for placed in self.get_data_blocks() if placed.id == block_id]
        return found[0] if len(found) == 1 else None

    def accepts_block(self, placed, request):
        """
        Whether ``placed`` takes forms from this visitor. For a layout that hides what's in it from
        some people: its value is in ``placed.parents``.
        """
        return True

    def serve(self, request, *args, **kwargs):
        block_id = request.POST.get("block")
        if not block_id or getattr(request, "is_preview", False):
            return super().serve(request, *args, **kwargs)
        child = self.find_data_block(block_id)
        if child and not self.accepts_block(child, request):
            child = None
        queries = get_queries(self, request)
        form = child and child.block.get_form(child.value, request, request.POST, request.FILES)
        if not form:
            return super().serve(request, *args, **kwargs)
        if too_many(request):
            form.add_error(None, "That’s a lot at once. Try again in ten minutes.")
        if form.is_valid():
            try:
                saved = form.save()
            except ValidationError as error:
                # What could only be known while saving, such as that the last place is gone.
                form.add_error(None, error)
            else:
                if hasattr(form, "get_success_url"):
                    return HttpResponseRedirect(form.get_success_url(saved))
                query = urlencode([*queries.searches(), ("sent", block_id)])
                return HttpResponseRedirect(f"{request.path}?{query}#block-{block_id}")
        request.sent_forms = {block_id: form}
        response = super().serve(request, *args, **kwargs)
        response.status_code = 422
        return response
