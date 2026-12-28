from django import forms

from .models import Booking, Talk


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ["talk", "name", "email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["talk"].queryset = Talk.objects.filter(is_public=True)
