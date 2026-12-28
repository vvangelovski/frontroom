from django import forms

from frontroom.forms import PublicFormMixin
from shop.models import Country, Notice, Order

from .basket import PICKUP


class AddForm(forms.Form):
    n = forms.IntegerField(label="Bottles", min_value=1, initial=1)
    text = forms.CharField(
        label="A name on the label, if you like",
        required=False,
        max_length=24,
        help_text="We print “Made for …” above the ingredients.",
    )

    def __init__(self, *args, product, offer, **kwargs):
        super().__init__(*args, label_suffix="", **kwargs)
        most = min(product.most, offer.left)
        self.fields["n"] = forms.IntegerField(
            label="Bottles", min_value=1, max_value=most, initial=1
        )
        if not product.takes_text:
            del self.fields["text"]


class NoticeForm(PublicFormMixin, forms.ModelForm):
    class Meta:
        model = Notice
        fields = ["email"]
        labels = {"email": "Your email address"}
        widgets = {"email": forms.EmailInput({"autocomplete": "email"})}


class WhereForm(forms.Form):
    to = forms.ChoiceField(label="Where should it go?")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, label_suffix="", **kwargs)
        self.fields["to"].choices = [
            ("", "Choose"),
            (PICKUP, "I’ll collect it"),
            *Country.objects.values_list("code", "name"),
        ]


class CheckoutForm(PublicFormMixin, forms.ModelForm):
    """Who it's for. What's in it, what it costs and the country come from the basket."""

    class Meta:
        model = Order
        # Named one by one: a status or a price must not get in from outside.
        fields = ["name", "email", "street", "more", "postcode", "city", "phone", "wish"]
        labels = {
            "more": "Flat, floor or company, if there is one",
            "phone": "Phone for the courier, if you like",
            "wish": "Anything we should know?",
        }
        widgets = {
            "name": forms.TextInput({"autocomplete": "name"}),
            "email": forms.EmailInput({"autocomplete": "email"}),
            "street": forms.TextInput({"autocomplete": "address-line1"}),
            "more": forms.TextInput({"autocomplete": "address-line2"}),
            "postcode": forms.TextInput({"autocomplete": "postal-code"}),
            "city": forms.TextInput({"autocomplete": "address-level2"}),
            "phone": forms.TextInput({"autocomplete": "tel", "type": "tel"}),
        }

    def __init__(self, *args, is_pickup=False, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ["street", "more", "postcode", "city"]:
            if is_pickup:
                del self.fields[name]
            elif name != "more":
                self.fields[name].required = True
        if is_pickup:
            self.fields["phone"].label = "Phone, if you like"

    def details(self):
        return {name: self.cleaned_data[name] for name in self._meta.fields if name in self.fields}
