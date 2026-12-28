from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import get_language

from frontroom.forms import PublicFormMixin

from .models import Booking, Talk
from .services import TalkFull, book

FULL = {"en": "This talk is full.", "de": "Dieser Vortrag ist ausgebucht."}


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ["talk", "name", "email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["talk"].queryset = Talk.objects.public()


class PublicBookingForm(PublicFormMixin, BookingForm):
    def save(self):
        data = self.cleaned_data
        try:
            return book(data["talk"], data["name"], data["email"])
        except TalkFull:
            raise ValidationError({"talk": FULL[get_language()]}) from None
