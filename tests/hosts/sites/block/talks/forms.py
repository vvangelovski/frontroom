from django import forms
from django.core.exceptions import ValidationError

from frontroom.forms import PublicFormMixin

from .models import Booking
from .services import TalkFull, book


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ["talk", "name", "email"]

    def __init__(self, *args, talks=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["talk"].queryset = talks


class PublicBookingForm(PublicFormMixin, BookingForm):
    """``records`` are the talks of this site, so a talk of the other one is refused."""

    def __init__(self, *args, records=None, **kwargs):
        super().__init__(*args, records=records, talks=records, **kwargs)

    def save(self):
        data = self.cleaned_data
        try:
            return book(data["talk"], data["name"], data["email"])
        except TalkFull:
            raise ValidationError({"talk": "This talk is full."}) from None
