from django import forms
from django.utils import timezone

from frontroom.forms import PublicFormMixin


class PickupForm(PublicFormMixin, forms.Form):
    name = forms.CharField(
        max_length=60, label="Name", widget=forms.TextInput({"autocomplete": "name"})
    )
    phone = forms.RegexField(
        r"^\+?[\d\s()/.-]{6,29}$",
        label="Phone",
        help_text="We only call if something is wrong with your order.",
        error_messages={"invalid": "Type a phone number, such as 070 123 456."},
        widget=forms.TextInput({"autocomplete": "tel", "type": "tel"}),
    )
    at = forms.ChoiceField(label="Pick up", required=False)

    def __init__(self, *args, branch, **kwargs):
        super().__init__(*args, **kwargs)
        self.times = {at.isoformat(): at for at in branch.pickup_times()}
        self.fields["at"].choices = [
            ("", f"As soon as possible, in about {branch.pickup_minutes} minutes"),
            *((key, timezone.localtime(at).strftime("%H:%M")) for key, at in self.times.items()),
        ]
        self.fields["at"].error_messages["invalid_choice"] = (
            "That’s too soon by now. Choose a later time."
        )

    def clean_at(self):
        return self.times.get(self.cleaned_data["at"])
