from django.contrib import messages
from django.shortcuts import redirect, render

from .forms import BookingForm
from .services import TalkFull, book


def book_talk(request):
    form = BookingForm(request.POST or None)
    if form.is_valid():
        try:
            book(**form.cleaned_data)
        except TalkFull:
            form.add_error("talk", "This talk is full.")
        else:
            messages.success(request, "See you there.")
            return redirect("talks")
    return render(request, "talks/book.html", {"form": form})
