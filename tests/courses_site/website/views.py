from django.http import HttpResponse
from django.shortcuts import get_object_or_404

from courses.models import Enrolment


def receipt(request, code):
    enrolment = get_object_or_404(Enrolment, code=code)
    return HttpResponse(f"{enrolment.name} is in {enrolment.course}")
