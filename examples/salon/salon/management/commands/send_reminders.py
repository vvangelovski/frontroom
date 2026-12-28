import logging
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.db.models import F, Q
from django.utils import timezone

from salon import letters
from salon.booking import REMIND
from salon.models import Booking

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        "Remind people of their appointment, a day before. Run it every ten minutes or so, or "
        "with --every 600 let it do that by itself."
    )

    def add_arguments(self, parser):
        parser.add_argument("--every", type=int, metavar="SECONDS")

    def handle(self, every=None, **options):
        while True:
            count = self.remind()
            self.stdout.write(f"{timezone.localtime():%H:%M} Sent {count} reminders.")
            if not every:
                return
            time.sleep(max(every, 1))
            close_old_connections()

    def remind(self):
        now = timezone.now()
        due = Booking.objects.filter(
            Q(reminded_of=None) | ~Q(reminded_of=F("starts")),
            status=Booking.Status.BOOKED,
            starts__gt=now,
            starts__lte=now + REMIND,
        ).exclude(email="")
        count = 0
        for booking in due.select_related("service", "stylist").order_by("starts"):
            # Whoever gets this one row sends it, if two of these run at once. It also skips one
            # that was moved or cancelled since the list was made.
            mine = due.filter(pk=booking.pk, starts=booking.starts)
            if not mine.update(reminded_of=booking.starts):
                continue
            try:
                count += letters.send(booking, "reminder")
            except Exception:
                log.exception("No reminder for booking %s. The next run tries again.", booking.pk)
                Booking.objects.filter(pk=booking.pk, reminded_of=booking.starts).update(
                    reminded_of=booking.reminded_of
                )
        return count
