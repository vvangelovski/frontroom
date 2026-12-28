"""
The emails to customers. The example prints them where ``runserver`` runs, see ``EMAIL_BACKEND`` in
the settings.
"""

import logging
from functools import partial

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from .models import PrivateLink

log = logging.getLogger(__name__)

SUBJECTS = {
    "booked": "Your appointment on {when}",
    "moved": "Your appointment is now on {when}",
    "cancelled": "Your appointment on {when} is cancelled",
    "link": "The page of your appointment on {when}",
    "reminder": "See you on {when}",
}


def send(booking, kind):
    """Whether it was sent. Not every booking made on the phone has an address."""
    if not booking.email:
        return False
    link, secret = PrivateLink.make(booking)
    site = booking.site.root_url if booking.site else settings.WAGTAILADMIN_BASE_URL
    when = timezone.localtime(booking.starts)
    text = render_to_string(
        "salon/letter.txt",
        {
            "booking": booking,
            "kind": kind,
            "link": f"{site}{reverse('open_link', args=[secret])}",
            "until": link.expires,
            "salon": settings.WAGTAIL_SITE_NAME,
        },
    )
    send_mail(
        SUBJECTS[kind].format(when=f"{when:%A} {when.day} {when:%B, %H:%M}"),
        text,
        None,
        [booking.email],
    )
    return True


def try_to_send(booking, kind):
    """The booking stands, even if the mail server doesn't."""
    try:
        send(booking, kind)
    except Exception:
        log.exception("No email about booking %s", booking.pk)


def send_after(booking, kind):
    """Once it's stored for good, and not at all if it isn't."""
    transaction.on_commit(partial(try_to_send, booking, kind))
