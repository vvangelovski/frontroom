"""Blocks that show visitors something of their own."""

from django.core.exceptions import ImproperlyConfigured
from django.utils.cache import add_never_cache_headers

from frontroom.datablocks import DataBlock, DataPageMixin


class PrivateDataBlock(DataBlock):
    """
    A block whose records depend on who's looking. ``get_own`` says what this visitor may see, as plain
    values that you name one by one. In Wagtail's preview it isn't asked: editors get ``get_sample``.
    """

    def get_own(self, value, request):
        """Plain values, or ``None`` if there's nothing for this visitor."""
        raise NotImplementedError

    def get_sample(self, value):
        """Made-up values of the same kind."""
        return None

    def is_sample(self, request):
        return request is None or getattr(request, "is_preview", False)

    def get_records(self, value, request):
        if self.is_sample(request):
            return self.get_sample(value)
        if not getattr(request, "is_private_page", False):
            # Without it, a cache could give this page to the next visitor.
            raise ImproperlyConfigured(
                f"{type(self).__name__} needs a page with PrivatePageMixin first in its bases."
            )
        return self.get_own(value, request)

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        context["is_sample"] = self.is_sample(context.get("request"))
        return context


class PrivatePageMixin(DataPageMixin):
    """In the place of ``DataPageMixin``. Keeps a page with such a block out of shared caches."""

    def serve(self, request, *args, **kwargs):
        request.is_private_page = True
        response = super().serve(request, *args, **kwargs)
        if any(isinstance(placed.block, PrivateDataBlock) for placed in self.get_data_blocks()):
            add_never_cache_headers(response)
            response["Referrer-Policy"] = "same-origin"
        return response
