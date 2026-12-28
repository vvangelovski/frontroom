"""The emails. The example prints them where ``runserver`` runs, see ``EMAIL_BACKEND``."""

import logging
from functools import partial

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string

log = logging.getLogger(__name__)

SUBJECTS = {
    "paid": "Your order {number}",
    "too_late": "Your order {number} came too late, and your money goes back",
    "sent": "Your order {number} is on its way",
    "collect": "Your order {number} is ready to collect",
    "cancelled": "Your order {number} is cancelled",
    "refunded": "Your money for order {number} goes back",
    "delayed": "A new date for your order {number}",
}


def send(order, kind):
    if kind == "sent" and order.is_pickup:
        kind = "collect"
    text = render_to_string(
        "shop/letter.txt",
        {
            "order": order,
            "kind": kind,
            "link": settings.WAGTAILADMIN_BASE_URL + order.get_absolute_url(),
            "shop": settings.WAGTAIL_SITE_NAME,
            "address": settings.SHOP_ADDRESS,
        },
    )
    send_mail(SUBJECTS[kind].format(number=order.number), text, None, [order.email])


def try_to_send(order, kind):
    """The order stands, even if the mail server doesn't."""
    try:
        send(order, kind)
    except Exception:
        log.exception("No email about order %s", order.pk)
        return False
    return True


def send_after(order, kind):
    """Once it's stored for good, and not at all if it isn't."""
    transaction.on_commit(partial(try_to_send, order, kind))


def send_notice(notice):
    product = notice.product
    context = {
        "product": product,
        "link": settings.WAGTAILADMIN_BASE_URL + product.get_absolute_url(),
        "shop": settings.WAGTAIL_SITE_NAME,
    }
    send_mail(
        f"{product} is back",
        render_to_string("shop/notice.txt", context),
        None,
        [notice.email],
    )
