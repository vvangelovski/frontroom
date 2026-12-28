from django.contrib import messages
from django.shortcuts import redirect, render

from .forms import BookingForm
from .models import Talk
from .services import TalkFull, book


def book_talk(request):
    form = BookingForm(request.POST or None, talks=Talk.objects.public(request))
    if form.is_valid():
        try:
            book(**form.cleaned_data)
        except TalkFull:
            form.add_error("talk", "This talk is full.")
        else:
            messages.success(request, "See you there.")
            return redirect("talks")
    wanted = request.GET.get("q", "")
    talks = Talk.objects.public(request).filter(title__icontains=wanted)
    return render(request, "talks/book.html", {"form": form, "talks": talks, "wanted": wanted})
