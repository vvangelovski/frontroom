from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache

from event.models import Session, Speaker, Ticket


def session(request, slug):
    found = get_object_or_404(Session.objects.exclude(kind="break"), slug=slug)
    return render(request, "website/session.html", {"session": found})


def speaker(request, slug):
    found = get_object_or_404(Speaker, slug=slug)
    return render(request, "website/speaker.html", {"speaker": found})


@never_cache
def ticket(request, code):
    found = get_object_or_404(Ticket.objects.select_related("kind"), code=code)
    if request.method == "POST":
        # Only while nobody has paid. After that it's for the organisers.
        Ticket.objects.filter(pk=found.pk, status="reserved").update(status="cancelled")
        return redirect(found)
    return render(request, "website/ticket.html", {"ticket": found})


def sold_out(request):
    return render(request, "website/sold_out.html", status=409)
