from django.contrib import admin, messages

from .models import Booking, Talk
from .services import TalkFull, book


@admin.register(Talk)
class TalkAdmin(admin.ModelAdmin):
    list_display = ["title", "seats", "is_public"]
    actions = ["book_for_a_caller"]

    @admin.action(description="Book a seat for a caller", permissions=["book"])
    def book_for_a_caller(self, request, talks):
        """Somebody on the telephone. The same function as for the website, so the same last seat."""
        for talk in talks:
            try:
                book(talk, "Caller", request.user.email)
            except TalkFull:
                self.message_user(request, f"{talk} is full.", messages.ERROR)
            else:
                self.message_user(request, f"One seat for {talk}.")

    def has_book_permission(self, request):
        return request.user.has_perm("talks.add_booking")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ["name", "talk"]
