from django.shortcuts import get_object_or_404, render

from places.models import Place


def place(request, slug):
    found = get_object_or_404(Place, slug=slug, status=Place.Status.PUBLISHED)
    has_point = None not in (found.latitude, found.longitude)
    context = {"place": found, "places": [found.as_marker()] if has_point else []}
    return render(request, "website/place.html", context)
