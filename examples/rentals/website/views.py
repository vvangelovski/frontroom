from calendar import Calendar
from datetime import timedelta

from django.core import signing
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from frontroom.forms import too_many
from homes.models import Booking

from .blocks import listed_homes
from .forms import BookingForm, StayFilter

SALT = "website.request"


def months(home, count=3):
    """The next months as weeks of days, each with whether that night is free."""
    today = timezone.localdate()
    first = today.replace(day=1)
    found = []
    last = first
    for _ in range(count):
        last = (last + timedelta(days=32)).replace(day=1)
    stays = list(
        home.bookings.exclude(status=Booking.Status.CANCELLED)
        .filter(departure__gt=today, arrival__lt=last)
        .values_list("arrival", "departure")
    )
    while first < last:
        weeks = [
            [
                None
                if day.month != first.month
                else {
                    "day": day,
                    "is_free": day >= today and not any(a <= day < d for a, d in stays),
                }
                for day in week
            ]
            for week in Calendar().monthdatescalendar(first.year, first.month)
        ]
        found.append({"first": first, "weeks": weeks})
        first = (first + timedelta(days=32)).replace(day=1)
    return found


def home(request, slug):
    found = get_object_or_404(listed_homes(), slug=slug)
    form = BookingForm(request.POST or None, home=found, initial=request.GET.dict())
    if request.method == "POST":
        if too_many(request):
            form.add_error(None, "That’s a lot at once. Try again in ten minutes.")
        if form.is_valid():
            if booking := form.save():
                return redirect("request", token=signing.dumps(booking.pk, salt=SALT))
            form.add_error("arrival", "Somebody was faster: these nights are taken now.")
    # Someone who searched for days sees what they cost.
    price = None
    asked = StayFilter(request.GET)
    if asked.is_valid() and asked.cleaned_data["arrival"]:
        days = {name: asked.cleaned_data[name] for name in ["arrival", "departure"]}
        price = Booking(home=found, **days).usual_price()
    context = {"home": found, "form": form, "months": months(found), "price": price}
    return render(request, "website/home.html", context, status=422 if form.errors else 200)


@never_cache
def booking_request(request, token):
    """``Booking`` has nothing that can't be guessed, so its number is signed."""
    try:
        number = signing.loads(token, salt=SALT)
    except signing.BadSignature:
        raise Http404 from None
    found = get_object_or_404(Booking.objects.select_related("home", "guest"), pk=number)
    return render(request, "website/request.html", {"booking": found})
