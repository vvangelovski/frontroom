from django import forms
from django.db import transaction
from django.utils.crypto import get_random_string
from django.utils.text import slugify

from frontroom.forms import PublicFormMixin
from places.models import Kind, Place


class PageField(forms.Field):
    """The number of a page. ``None``, so the first one, for everything that isn't a number from 1 up."""

    widget = forms.HiddenInput

    def to_python(self, value):
        value = value or ""
        # Nobody has a page with ten digits, and Python takes its time for one with thousands.
        is_number = value.isascii() and value.isdigit()
        return int(value.lstrip("0")[:9] or 0) or None if is_number else None


class PlaceFilter(forms.Form):
    q = forms.CharField(required=False, label="Search", max_length=100)
    kind = forms.ModelChoiceField(
        Kind.objects.all(),
        required=False,
        to_field_name="slug",
        label="What’s broken",
        empty_label="Anything",
    )
    # Here, so that it's kept with the search, and gets a name of its own beside another list.
    page = PageField(required=False)

    def hidden_fields(self):
        """Not in the form: a new search begins at its first page."""
        return []


class PlaceForm(PublicFormMixin, forms.ModelForm):
    """Sent by strangers. Nothing from here shows before an editor publishes it."""

    sent_by = forms.EmailField(
        label="Your email", help_text="In case we have a question. We don’t show it."
    )

    class Meta:
        model = Place
        fields = ["name", "kinds", "summary", "street", "area", "hours", "phone", "website"]
        widgets = {"kinds": forms.CheckboxSelectMultiple}
        labels = {
            "name": "Name of the place",
            "kinds": "What they repair",
            "summary": "In one sentence",
        }
        help_texts = {"summary": ""}

    @transaction.atomic
    def save(self):
        place = super().save(commit=False)
        place.sent_by = self.cleaned_data["sent_by"]
        place.slug = f"{slugify(place.name)[:100] or 'place'}-{get_random_string(5).lower()}"
        place.save()
        self.save_m2m()
        return place
