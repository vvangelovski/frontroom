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

The template gets ``records``, ``form``, ``filters``, ``block_id`` and ``is_sent``. The model of the
page needs ``DataPageMixin``. ``frontroom/page.html`` passes on the ``block_id``.
"""

from urllib.parse import urlencode

from django.http import HttpResponseRedirect
from wagtail import blocks
from wagtail.fields import StreamField

from .forms import too_many


class DataBlock(blocks.StructBlock):
    def get_records(self, value, request):
        """Only what the whole world may see. ``request`` can be None."""
        raise NotImplementedError

    def filter_records(self, records, filters):
        """``filters`` is the cleaned data of ``filter_class``."""
        return records

    def get_form(self, value, request, data=None, files=None):
        form_class = getattr(self.meta, "form_class", None)
        if form_class is None:
            return None
        # A link such as ?course=bread fills in the form.
        initial = request.GET.dict() if request else None
        return form_class(
            data,
            files,
            initial=initial,
            records=self.get_records(value, request),
            # Two of these blocks can be on one page.
            auto_id=f"id_%s_{id(value)}",
        )

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        request = context.get("request")
        block_id = context.get("block_id")
        query = request.GET if request else {}
        records = self.get_records(value, request)
        filters = None
        if filter_class := getattr(self.meta, "filter_class", None):
            filters = filter_class(query or None, label_suffix="")
            if filters.is_valid():
                records = self.filter_records(records, filters.cleaned_data)
        sent = getattr(request, "sent_forms", {}).get(block_id)
        context.update(
            records=records,
            filters=filters,
            form=sent or self.get_form(value, request),
            is_sent=bool(block_id) and query.get("sent") == block_id,
            live=getattr(self.meta, "live", None),
        )
        return context


class DataPageMixin:
    """For a page with data blocks. Takes the forms that visitors send from them."""

    def find_data_block(self, block_id):
        for field in self._meta.get_fields():
            if isinstance(field, StreamField):
                for child in getattr(self, field.name):
                    if child.id == block_id and isinstance(child.block, DataBlock):
                        return child
        return None

    def serve(self, request, *args, **kwargs):
        block_id = request.POST.get("block")
        child = self.find_data_block(block_id) if block_id else None
        form = child and child.block.get_form(child.value, request, request.POST, request.FILES)
        if not form:
            return super().serve(request, *args, **kwargs)
        if too_many(request):
            form.add_error(None, "That’s a lot at once. Try again in ten minutes.")
        if form.is_valid():
            saved = form.save()
            if hasattr(form, "get_success_url"):
                return HttpResponseRedirect(form.get_success_url(saved))
            query = urlencode({"sent": block_id})
            return HttpResponseRedirect(f"{request.path}?{query}#block-{block_id}")
        request.sent_forms = {block_id: form}
        response = super().serve(request, *args, **kwargs)
        response.status_code = 422
        return response
