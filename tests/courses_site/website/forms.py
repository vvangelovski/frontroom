from django import forms
from django.core.exceptions import ValidationError
from django.urls import reverse

from courses.models import Topic
from courses.services import CourseFull, enrol
from frontroom.forms import PublicFormMixin


class CourseFilter(forms.Form):
    q = forms.CharField(required=False, label="Search", max_length=100)
    topic = forms.ModelMultipleChoiceField(
        Topic.objects.all(), required=False, to_field_name="slug", label="Topics"
    )


class EnrolmentForm(PublicFormMixin, forms.Form):
    course = forms.ModelChoiceField(None, to_field_name="slug")
    name = forms.CharField(max_length=100)
    email = forms.EmailField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = self.records

    def save(self):
        data = self.cleaned_data
        try:
            return enrol(data["course"], data["name"], data["email"])
        except CourseFull:
            raise ValidationError({"course": "The last place has just gone."}) from None


class ReceiptForm(EnrolmentForm):
    def get_success_url(self, enrolment):
        return reverse("receipt", args=[enrolment.code])
