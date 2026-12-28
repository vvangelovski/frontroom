from django.db.models import Count, F, IntegerField
from wagtail import blocks

from courses.models import Course
from frontroom.datablocks import DataBlock

from .forms import CourseFilter, EnrolmentForm, ReceiptForm


class CoursesBlock(DataBlock):
    school = blocks.CharBlock()

    def get_records(self, value, request):
        found = Course.objects.filter(school=value["school"])
        if request is None or not request.user.is_authenticated:
            found = found.filter(members_only=False)
        return found

    def filter_records(self, records, filters):
        records = records.filter(name__icontains=filters["q"])
        if filters["topic"]:
            records = records.filter(topics__in=filters["topic"]).distinct()
        return records

    class Meta:
        template = "website/blocks/courses.html"
        filter_class = CourseFilter
        form_class = EnrolmentForm


class ReceiptCoursesBlock(CoursesBlock):
    class Meta:
        form_class = ReceiptForm


class SeatsBlock(CoursesBlock):
    """Shows how many places are left, and keeps that up to date."""

    def get_records(self, value, request):
        left = F("places") - Count("enrolments", distinct=True, output_field=IntegerField())
        return super().get_records(value, request).annotate(left=left).order_by("name")

    class Meta:
        template = "website/blocks/seats.html"
        live = 20


class ColumnBlock(blocks.StreamBlock):
    text = blocks.RichTextBlock()
    courses = CoursesBlock()
    receipt_courses = ReceiptCoursesBlock()
    seats = SeatsBlock()


class TwoColumnsBlock(blocks.StructBlock):
    """Two streams beside each other: editors can put anything in them."""

    members_only = blocks.BooleanBlock(required=False)
    left = ColumnBlock(required=False)
    right = ColumnBlock(required=False)

    class Meta:
        template = "website/blocks/two_columns.html"


class PairBlock(blocks.StructBlock):
    """Two data blocks with a name each, straight in the layout."""

    first = CoursesBlock()
    second = CoursesBlock()

    class Meta:
        template = "website/blocks/pair.html"
