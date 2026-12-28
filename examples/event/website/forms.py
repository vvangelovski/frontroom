from django import forms
from django.db import transaction
from django.urls import reverse

from event.models import Ticket, TicketKind
from frontroom.forms import PublicFormMixin


class TicketChoice(forms.ModelChoiceField):
    def label_from_instance(self, kind):
        return f"{kind.name}, €{kind.price:.0f}"


class TicketForm(PublicFormMixin, forms.ModelForm):
    kind = TicketChoice(None, label="Ticket", empty_label="Choose")

    class Meta:
        model = Ticket
        fields = ["kind", "name", "email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["kind"].queryset = self.records.filter(left__gt=0)

    @transaction.atomic
    def save(self):
        """Two people can want the last one, so look again while nobody else can."""
        kind = TicketKind.objects.select_for_update().get(pk=self.cleaned_data["kind"].pk)
        if TicketKind.objects.with_left().get(pk=kind.pk).left < 1:
            return None
        return super().save()

    def get_success_url(self, ticket):
        return ticket.get_absolute_url() if ticket else reverse("sold_out")
