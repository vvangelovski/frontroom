"""
Which part of an address belongs to which data block.

A search has short names, such as ``?q=pottery``, as long as no other search on the page has a field
with that name. Otherwise the id of the block comes first: ``?3f2a…-q=pottery``. Both are always
understood, but a short name is ignored where it could be meant for several blocks.
"""

from django import forms
from django.http import QueryDict

FORM = "form-"  # After the id, for what a link fills in: ?3f2a…-form-course=bread


def claims(form_class, key):
    """Whether ``key`` is a field of ``form_class``, or a part of one such as "day_month"."""
    fields = getattr(form_class, "base_fields", {})
    if key in fields:
        return True
    return any(
        key.startswith(f"{name}_")
        for name, field in fields.items()
        if isinstance(field.widget, (forms.MultiWidget, forms.SelectDateWidget))
    )


class BlockQueries:
    """The address of one request, divided over the data blocks of its page."""

    def __init__(self, page, placed, query):
        self.page = page
        self.placed = placed
        self.query = query

    def find(self, value):
        return next((placed for placed in self.placed if placed.value is value), None)

    def others(self, placed, kind):
        """``form_class`` or ``filter_class``, as ``kind`` says, of the other blocks."""
        found = [getattr(p.block.meta, kind, None) for p in self.placed if p is not placed]
        return [form_class for form_class in found if form_class]

    def full_names(self, placed, kind=""):
        """{name: key} of what's in the address for this block only."""
        if not placed.id:
            return {}
        prefix = f"{placed.id}-{kind}"
        found = {key.removeprefix(prefix): key for key in self.query if key.startswith(prefix)}
        return {n: key for n, key in found.items() if kind or not n.startswith(FORM)}

    def short_names(self, placed, kind):
        """The same for keys that nobody else has a use for."""
        others = self.others(placed, kind)
        if getattr(placed.block.meta, kind, None) in others:
            return {}
        full = {key for p in self.placed for key in self.full_names(p)}
        full |= {key for p in self.placed for key in self.full_names(p, FORM)}
        return {
            key: key
            for key in self.query
            if key != "sent" and key not in full and not any(claims(o, key) for o in others)
        }

    def prefix(self, placed):
        """For the names of the search, or ``None`` if short ones will do."""
        own = getattr(placed.block.meta, "filter_class", None)
        fields = getattr(own, "base_fields", {})
        for other in self.others(placed, "filter_class"):
            if other is own or any(name in fields for name in getattr(other, "base_fields", {})):
                # Without an id it can't be found again, but its fields still need ids of their own.
                return placed.id or f"block{id(placed.value)}"
        return None

    def get_filters(self, placed):
        filter_class = placed.block.meta.filter_class
        full = self.full_names(placed)
        short = self.short_names(placed, "filter_class")
        own = {name: key for name, key in short.items() if claims(filter_class, name)}
        prefix = self.prefix(placed)
        names = full or (own if prefix else short)
        data = QueryDict(mutable=True)
        for name, key in names.items():
            data.setlist(f"{prefix}-{name}" if prefix else name, self.query.getlist(key))
        # A form of a project may not know about prefixes, so it only gets one if it needs it.
        extra = {"prefix": prefix} if prefix else {}
        filters = filter_class(data or None, label_suffix="", **extra)
        # A browser replaces the whole query by the fields of the form. fields.html adds these.
        filters.kept_searches = self.searches(placed)
        filters.replaces = [*full.values(), *own]
        return filters

    def searches(self, without=None):
        """[(name, value)] of every search in the address, except of the block ``without``."""
        found = []
        for placed in self.placed:
            filter_class = getattr(placed.block.meta, "filter_class", None)
            if filter_class is None or placed is without:
                continue
            names = self.full_names(placed) or {
                name: key
                for name, key in self.short_names(placed, "filter_class").items()
                if claims(filter_class, name)
            }
            prefix = self.prefix(placed)
            for name, key in names.items():
                full = f"{prefix}-{name}" if prefix else name
                found += [(full, value) for value in self.query.getlist(key)]
        return found

    def get_initial(self, placed):
        """What a link such as ?course=bread fills in."""
        names = self.full_names(placed, FORM) or self.short_names(placed, "form_class")
        return {name: self.query[key] for name, key in names.items()}
