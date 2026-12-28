from django import forms
from django.core.cache import cache


class PublicFormMixin:
    """
    For forms that strangers send. ``records`` are what the block shows: use them as the
    queryset of a choice, so that nobody can pick something that isn't on offer.
    """

    def __init__(self, *args, records=None, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)
        self.records = records
        # People don't see this one. Programs that fill in everything give themselves away.
        self.fields["leave_empty"] = forms.CharField(
            required=False,
            label="Leave this empty",
            widget=forms.TextInput({"autocomplete": "off", "tabindex": "-1"}),
        )

    def clean(self):
        cleaned = super().clean()
        if self.data.get(self.add_prefix("leave_empty")):
            raise forms.ValidationError("This couldn’t be sent. Please try again.")
        return self.cleaned_data if cleaned is None else cleaned


def too_many(request, name="form", limit=20, seconds=600):
    """
    Whether this address sent too many. Counts per server process with Django's default cache,
    and per proxy if there's one in front: set both right before going public.
    """
    key = f"frontroom-sent-{name}-{request.META.get('REMOTE_ADDR')}"
    cache.add(key, 0, seconds)
    try:
        return cache.incr(key) > limit
    except ValueError:  # It ran out in between.
        return False
