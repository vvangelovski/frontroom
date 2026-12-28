from django import forms
from django.core.exceptions import ValidationError

from frontroom.forms import PublicFormMixin

from .models import Booking, Talk
from .services import TalkFull, book


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ["talk", "name", "email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["talk"].queryset = Talk.objects.filter(is_public=True)


class TalkFilter(forms.Form):
    q = forms.CharField(required=False, label="Search", max_length=50)
    # Isn't in the search on the page, so that a new one begins at the first page.
    page = forms.IntegerField(required=False, min_value=1)


class PublicBookingForm(PublicFormMixin, BookingForm):
    """``records`` is what the block shows, and nobody can choose anything else."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["talk"].queryset = self.records

    def save(self):
        data = self.cleaned_data
        try:
            return book(data["talk"], data["name"], data["email"])
        except TalkFull:
            raise ValidationError({"talk": "This talk is full."}) from None
