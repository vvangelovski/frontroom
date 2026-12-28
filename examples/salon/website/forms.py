from datetime import datetime, timedelta

from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.formats import date_format

from frontroom.forms import PublicFormMixin
from salon import access
from salon import booking as service
from salon.models import Booking, Taken
from salon.times import last_day, offered


class DetailsForm(PublicFormMixin, forms.ModelForm):
    """Who it's for. The service, stylist and time are in the address of the page."""

    class Meta:
        model = Booking
        # Named one by one: a status or a price must not get in from outside.
        fields = ["name", "email", "phone", "wish"]
        labels = {"phone": "Phone, if you like", "wish": "Anything we should know?"}
        widgets = {
            "name": forms.TextInput({"autocomplete": "name"}),
            "email": forms.EmailInput({"autocomplete": "email"}),
            "phone": forms.TextInput({"autocomplete": "tel", "type": "tel"}),
            "wish": forms.Textarea({"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The front desk can do without one. Here, it's how people get back to their booking.
        self.fields["email"].required = True

    def _post_clean(self):
        """Not the rules of the whole booking: ``salon.booking.book()`` has those."""

    def details(self):
        return {name: self.cleaned_data[name] for name in self._meta.fields}


class AskForm(PublicFormMixin, forms.Form):
    email = forms.EmailField(
        label="The email address that you booked with",
        widget=forms.EmailInput({"autocomplete": "email"}),
    )


class DayForm(forms.Form):
    """From which day on the page shows free times."""

    day = forms.DateField(
        required=False,
        label="Show times from",
        widget=forms.DateInput({"type": "date"}, "%Y-%m-%d"),
    )


class AppointmentForm(PublicFormMixin, forms.Form):
    """
    Something that a customer can do with their own booking. ``do()`` calls the function that staff use
    too, and that one decides. What's here only turns its answer into words.
    """

    name = ""
    title = ""
    button = ""

    def __init__(self, *args, visit, address="", **kwargs):
        super().__init__(*args, **kwargs)
        self.visit = visit
        self.address = address

    def show(self, visit, day=None):
        """Called just before it's shown, with the booking as it is by then."""
        self.visit = visit

    def do(self, **rules):
        raise NotImplementedError

    def save(self):
        visit = self.visit
        # Not a field, because after an error the form has to be about what they see then.
        rules = {"seen": self.data.get("seen", ""), "may": visit.may}
        try:
            with transaction.atomic():
                done = self.do(**rules)
                access.record(self.name, done, user=visit.user, link=visit.link)
        except Exception as problem:
            if not (words := self.explain(problem)):
                raise
            access.record(access.What.TURNED_DOWN, visit.booking, user=visit.user, link=visit.link)
            raise ValidationError(words) from None
        return done

    def explain(self, problem):
        """In words for the customer, or ``None`` if it's a mistake of ours."""
        if isinstance(problem, service.Changed):
            return "This appointment has changed since you opened the page. Look at it again."
        if isinstance(problem, service.TooLate):
            self.visit.booking.refresh_from_db(fields=["status"])
            if self.visit.booking.status == Booking.Status.CANCELLED:
                return "This appointment is cancelled already."
            return "This can’t be changed here any more. Please call us."
        if isinstance(problem, service.NotTheirs):
            return "This link doesn’t work any more."
        return None

    def get_success_url(self, booking):
        return self.address


class MoveForm(AppointmentForm):
    name = "move"
    title = "Move it"
    button = "Move it here"

    start = forms.ChoiceField(
        label="New time",
        error_messages={
            "required": "Choose a time.",
            "invalid_choice": "That time is taken now. Please choose another one.",
        },
    )
    wish = forms.CharField(
        label="Anything we should know?",
        max_length=500,
        required=False,
        widget=forms.Textarea({"rows": 3}),
    )

    def __init__(self, *args, visit, **kwargs):
        initial = {"wish": visit.booking.wish}
        super().__init__(*args, visit=visit, initial=initial, **kwargs)
        self.fields["start"].choices = self.read_times()

    def read_times(self):
        """All that are free with the same stylist, as [(day, [(moment, clock)])]."""
        booking, today = self.visit.booking, timezone.localdate()
        stylists = booking.service.stylists.public().filter(pk=booking.stylist_id)
        found = offered(booking.service, stylists, today, last_day(), booking)
        self.days = []
        for day, times in found.items():
            # Moving it to where it is isn't moving.
            free = [timezone.localtime(time) for time in times if time != booking.starts]
            if free:
                self.days.append((day, [(t.isoformat(), date_format(t, "H:i")) for t in free]))
        return [(date_format(day, "l j F"), times) for day, times in self.days]

    def show(self, visit, day=None):
        """A week of them. The form takes the others too, so it doesn't matter what was shown."""
        super().show(visit)
        self.read_times()
        first = day or timezone.localdate()
        week = [
            (date_format(day, "l j F"), times)
            for day, times in self.days
            if first <= day < first + timedelta(days=7)
        ]
        self.has_times = bool(week)
        self.fields["start"].widget.choices = [("", "Choose a time"), *week]

    def do(self, **rules):
        start = datetime.fromisoformat(self.cleaned_data["start"])
        wish = self.cleaned_data["wish"]
        return service.move(
            self.visit.booking, start, self.visit.booking.stylist, wish=wish, **rules
        )

    def explain(self, problem):
        if isinstance(problem, Taken):
            return {"start": self.fields["start"].error_messages["invalid_choice"]}
        return super().explain(problem)


class CancelForm(AppointmentForm):
    name = "cancel"
    title = "Cancel it"
    button = "Yes, cancel it"

    def do(self, **rules):
        return service.cancel(self.visit.booking, by_customer=True, **rules)


# All that customers can do. Nothing else that a page or a visitor names is tried.
ACTIONS = {form.name: form for form in [MoveForm, CancelForm]}
