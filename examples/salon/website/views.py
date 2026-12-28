from datetime import date, datetime, timedelta
from urllib.parse import urlencode

from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from wagtail.models import Site

from frontroom.forms import too_many
from salon import access, letters
from salon import booking as actions
from salon.models import Service, Taken
from salon.times import able, last_day, offered

from .forms import AskForm, DetailsForm
from .models import appointment_page

DAYS = 14
FASTER = "Somebody was faster: that time is taken now. Please choose another one."


class Picker:
    """Stylist, day and time, all of them in the address. Nothing here needs JavaScript."""

    def __init__(self, request, service, booking=None):
        self.booking = booking
        self.stylists = list(able(service))
        asked = request.GET.get("stylist", "")
        self.stylist = next((s for s in self.stylists if s.slug == asked), None)
        chosen = [self.stylist] if self.stylist else self.stylists
        today = timezone.localdate()
        found = offered(service, chosen, today, last_day(), booking)
        if booking:
            # Moving it to where it is isn't moving.
            for times in found.values():
                if times.get(booking.starts) == [booking.stylist]:
                    del times[booking.starts]
        self.time = self.read_time(request.GET.get("time", ""))
        self.is_gone = bool(request.GET.get("time")) and not (
            self.time and self.time in found.get(timezone.localdate(self.time), {})
        )
        self.day = self.read_day(request, found)
        start = today + timedelta(days=(self.day - today).days // DAYS * DAYS)
        self.days = [
            {"day": day, "count": len(found[day]), "is_chosen": day == self.day}
            for day in (start + timedelta(days=n) for n in range(DAYS))
            if day in found
        ]
        self.earlier = start - timedelta(days=DAYS) if start > today else None
        later = start + timedelta(days=DAYS)
        self.later = later if later in found else None
        noon = 12
        times = list(found[self.day])
        self.parts = [
            ("Morning", [t for t in times if timezone.localtime(t).hour < noon]),
            ("Afternoon", [t for t in times if timezone.localtime(t).hour >= noon]),
        ]

    def read_time(self, text):
        try:
            time = datetime.fromisoformat(text)
            if time.tzinfo or not date.today().year - 1 <= time.year <= date.today().year + 1:
                return None
            return timezone.make_aware(time)
        except ValueError:
            return None

    def read_day(self, request, found):
        """The one they asked for, or the first that has something."""
        if self.time and timezone.localdate(self.time) in found:
            return timezone.localdate(self.time)
        try:
            day = date.fromisoformat(request.GET.get("day", ""))
        except ValueError:
            day = None
        if day in found:
            return day
        return next((day for day, times in found.items() if times), min(found))


def book(request, slug):
    service = get_object_or_404(Service.objects.public(), slug=slug)
    form = DetailsForm(request.POST or None)
    status = 200
    if request.method == "POST":
        status = 422
        picker = Picker(request, service)
        if too_many(request):
            form.add_error(None, "That’s a lot at once. Try again in ten minutes.")
        theirs = {"site": Site.find_for_request(request)}
        # Whoever works here books for others.
        if request.user.is_authenticated and not request.user.is_staff:
            theirs["customer"] = request.user
        if picker.time and form.is_valid():
            try:
                booking = actions.book(
                    service, picker.time, picker.stylist, **form.details(), **theirs
                )
            except Taken:
                pass
            else:
                return redirect(booking)
    # Read again, because the time may have gone in the meantime.
    picker = Picker(request, service)
    context = {"service": service, "form": form, "picker": picker, "gone": FASTER}
    return render(request, "website/book.html", context, status=status)


def find(request, code):
    return get_object_or_404(access.bookings(request), code=code)


def still_has(code):
    """Staff can stop this address while its page is open."""
    return lambda fresh: fresh.code == code


@never_cache
def booking(request, code):
    found = find(request, code)
    is_late = False
    if request.method == "POST":
        try:
            actions.cancel(found, by_customer=True, may=still_has(code))
            return redirect(found)
        except actions.NotTheirs:
            raise Http404 from None
        except actions.TooLate:
            is_late = True
            found = find(request, code)
    context = {"booking": found, "can_change": actions.can_change(found), "is_late": is_late}
    return render(request, "website/booking.html", context, status=422 if is_late else 200)


@never_cache
def move(request, code):
    found = find(request, code)
    if not actions.can_change(found):
        return redirect(found)
    picker = Picker(request, found.service, found)
    status = 200
    if request.method == "POST" and picker.time:
        try:
            moved = actions.move(found, picker.time, picker.stylist, may=still_has(code))
            return redirect(moved)
        except actions.NotTheirs:
            raise Http404 from None
        except actions.TooLate:
            return redirect(found)
        except Taken:
            status = 422
            picker = Picker(request, found.service, found)
    context = {"booking": found, "service": found.service, "picker": picker, "gone": FASTER}
    return render(request, "website/move.html", context, status=status)


@never_cache
def open_link(request, secret):
    """
    From an email. Only opens the door, whoever or whatever follows the link, and goes on to an address
    without the secret. The same answer for an old, a stopped and an unknown one.
    """
    booking = access.open_link(request, secret)
    page = booking and appointment_page(request)
    if page:
        response = redirect(f"{page.get_url(request)}?{urlencode({'booking': booking.pk})}")
    else:
        response = redirect(f"{reverse('ask_link')}?{'closed' if booking else 'old'}=1")
    response["Referrer-Policy"] = "no-referrer"
    return response


@never_cache
def ask_link(request):
    """Whether we know the address or not, the answer is the same."""
    form = AskForm(request.POST or None)
    status = 200
    if request.method == "POST":
        status = 422
        if too_many(request, "ask", limit=5):
            form.add_error(None, "That’s a lot at once. Try again in ten minutes, or call us.")
        if form.is_valid():
            for booking in access.can_ask(request, form.cleaned_data["email"]):
                letters.try_to_send(booking, "link")
                access.record(access.What.ASKED, booking)
            return redirect(f"{reverse('ask_link')}?sent=1")
    context = {
        "form": form,
        "is_old": "old" in request.GET,
        "is_closed": "closed" in request.GET,
        "is_sent": "sent" in request.GET,
    }
    return render(request, "website/ask_link.html", context, status=status)
