from django import forms

from frontroom.forms import PublicFormMixin
from salon.models import Booking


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
