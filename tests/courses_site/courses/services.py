from django.db import transaction

from .models import Course, Enrolment


class CourseFull(Exception):
    pass


@transaction.atomic
def enrol(course, name, email):
    """Also used by staff and by imports, so it knows nothing of forms."""
    enrolment = Enrolment.objects.create(course=course, name=name, email=email)
    locked = Course.objects.select_for_update().get(pk=course.pk)
    if locked.enrolments.count() > locked.places:
        raise CourseFull  # Takes back the enrolment too.
    return enrolment
