from datetime import timedelta

from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from frontroom.forms import PublicFormMixin
from homes.models import Booking, Guest, Home

LONGEST = 28
AHEAD = 365


def date_box():
    return forms.DateInput({"type": "date"}, format="%Y-%m-%d")


def check_dates(arrival, departure):
    """Also keeps someone from asking for the price of a million nights."""
    today = timezone.localdate()
    if arrival < today:
        raise ValidationError({"arrival": "That day is over."})
    if departure <= arrival:
        raise ValidationError({"departure": "This has to be after the arrival."})
    if (departure - arrival).days > LONGEST:
        raise ValidationError({"departure": f"Write to us for more than {LONGEST} nights."})
    if departure > today + timedelta(days=AHEAD):
        raise ValidationError({"departure": "We don’t plan more than a year ahead."})


class StayFilter(forms.Form):
    arrival = forms.DateField(required=False, widget=date_box())
    departure = forms.DateField(required=False, widget=date_box())
    people = forms.IntegerField(required=False, min_value=1, max_value=30)

    def clean(self):
        arrival, departure = (self.cleaned_data.get(n) for n in ["arrival", "departure"])
        if arrival and departure:
            check_dates(arrival, departure)
        elif (arrival or departure) and not self.errors:
            empty = "departure" if arrival else "arrival"
            raise ValidationError({empty: "Give both days, or neither."})
        return self.cleaned_data


class BookingForm(PublicFormMixin, forms.ModelForm):
    name = forms.CharField(max_length=100, widget=forms.TextInput({"autocomplete": "name"}))
    email = forms.EmailField(widget=forms.EmailInput({"autocomplete": "email"}))

    class Meta:
        model = Booking
        fields = ["arrival", "departure", "people", "with_pet", "notes"]
        widgets = {"arrival": date_box(), "departure": date_box()}
        labels = {"with_pet": "With a pet", "notes": "Anything we should know?"}

    def __init__(self, *args, home, **kwargs):
        super().__init__(*args, **kwargs)
        # The rules of the model, such as no other booking for these nights, need the home.
        self.instance.home = home
        self.order_fields(["arrival", "departure", "people", "with_pet", "name", "email"])
        if not home.pets_allowed:
            del self.fields["with_pet"]

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("arrival") and cleaned.get("departure"):
            check_dates(cleaned["arrival"], cleaned["departure"])
        return cleaned

    @transaction.atomic
    def save(self):
        """
        ``None`` if somebody took these nights since the form was checked. Others wait at the
        first line until this is done.
        """
        Home.objects.select_for_update().get(pk=self.instance.home_id)
        if self.instance.overlapping().exists():
            return None
        booking = self.instance
        booking.guest = Guest.objects.create(
            name=self.cleaned_data["name"], email=self.cleaned_data["email"]
        )
        booking.price = booking.usual_price()
        booking.save()
        return booking
