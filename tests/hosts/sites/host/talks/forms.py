from django import forms

from .models import Booking


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ["talk", "name", "email"]

    def __init__(self, *args, talks=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["talk"].queryset = talks
