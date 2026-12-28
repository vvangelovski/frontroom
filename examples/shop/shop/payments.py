"""
Taking money and giving it back.

With ``STRIPE_SECRET_KEY`` set, customers pay on Stripe's own page (Checkout), so no card number ever gets
here. Without it there's a page that only pretends, for a computer of your own.

An order is paid when Stripe says so, in one of three ways: a message to ``/payments/stripe/``, the
customer coming back from Stripe's page, or ``shop_chores`` asking about an order that ran out. All of them
end in ``orders.pay()``, which counts a payment once.
"""

import logging
from datetime import timedelta

from django.conf import settings
from django.core.checks import Error, Tags, Warning, register
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import get_random_string

from .models import Order, Refund

log = logging.getLogger(__name__)
CLOSES = timedelta(minutes=31)  # Stripe's page. It wants 30 at least.
HOLD = timedelta(minutes=40)  # The bottles, a bit longer, because its message can take a while.


class Trouble(Exception):
    """The payment service doesn't answer, or refuses."""


def is_real():
    return bool(settings.STRIPE_SECRET_KEY)


def client():
    import stripe

    return stripe.StripeClient(settings.STRIPE_SECRET_KEY, max_network_retries=2)


def ask(call, *args, **kwargs):
    import stripe

    try:
        return call(*args, **kwargs)
    except stripe.StripeError as error:
        raise Trouble(str(error)) from error


def address(name, order):
    return settings.WAGTAILADMIN_BASE_URL + reverse(name, args=[order.code])


def cents(amount):
    return int(amount * 100)


def can_start(order):
    """Whether there's a page to pay on, and it's still open."""
    return order.is_held and order.held_until - timezone.now() > HOLD - CLOSES


def start(order):
    """The page to pay on. The same one each time, so that nobody pays in two tabs."""
    order = Order.objects.get(pk=order.pk)
    if order.session_url:
        return order.session_url
    if is_real():
        session = ask(client().v1.checkout.sessions.create, params=describe(order))
        name, url = session.id, session.url
    elif not settings.DEBUG:
        raise Trouble("There’s no STRIPE_SECRET_KEY")
    else:
        name, url = f"pretend_{get_random_string(12)}", reverse("pretend", args=[order.code])
    with transaction.atomic():
        fresh = Order.objects.select_for_update().get(pk=order.pk)
        if not fresh.session_url:
            fresh.session, fresh.session_url = name, url
            if fresh.is_held:
                # The first try may have failed. The page is open for as long as if it hadn't.
                fresh.held_until = timezone.now() + HOLD
            fresh.save(update_fields=["session", "session_url", "held_until"])
    if fresh.session != name and is_real():
        # Two clicks at once: only one of the two pages stays open.
        ask(client().v1.checkout.sessions.expire, name)
    return fresh.session_url


def describe(order):
    lines = [(str(line.product), line.quantity, line.price) for line in order.lines.all()]
    if order.shipping:
        lines.append(("Shipping", 1, order.shipping))
    return {
        "mode": "payment",
        # Those that say at once whether it worked. A bank transfer would hold the bottles for days.
        "allowed_payment_method_types": ["card"],
        "customer_email": order.email,
        "client_reference_id": order.number,
        "metadata": {"order": str(order.pk)},
        "line_items": [
            {
                "quantity": quantity,
                "price_data": {
                    "currency": "eur",
                    "unit_amount": cents(price),
                    "product_data": {"name": name},
                },
            }
            for name, quantity, price in lines
        ],
        "expires_at": int((timezone.now() + CLOSES).timestamp()),
        "success_url": address("paid", order),
        "cancel_url": address("order", order),
    }


def paid_with(session):
    """The number of the payment, or None if there's none (yet)."""
    return session.payment_intent if session.payment_status == "paid" else None


def look(order):
    """Asks whether it's paid."""
    if not order.session or not is_real():
        return None
    return paid_with(ask(client().v1.checkout.sessions.retrieve, order.session))


def close(order):
    """Nobody can pay on that page any more. If somebody has, the number of the payment."""
    if not order.session or not is_real():
        return None
    try:
        ask(client().v1.checkout.sessions.expire, order.session)
    except Trouble:
        # Stripe refuses when it's paid, or closed already.
        session = ask(client().v1.checkout.sessions.retrieve, order.session)
        if session.status == "open":
            raise
        return paid_with(session)
    return None


def try_to_refund(refund):
    """If it doesn't work, it stays on the list, and ``shop_chores`` tries again."""
    try:
        if is_real():
            ask(
                client().v1.refunds.create,
                params={"payment_intent": refund.payment, "amount": cents(refund.amount)},
                # However often we ask, the money goes back once.
                options={"idempotency_key": f"refund-{refund.pk}-{refund.payment}"},
            )
    except Trouble:
        log.exception("Refund %s failed", refund.pk)
        return False
    Refund.objects.filter(pk=refund.pk).update(done=timezone.now())
    return True


def read_message(body, signature):
    """
    What Stripe tells us: the kind of event, our number of the order, the session, and the payment if
    there's one. ``ValueError`` if it isn't from Stripe.
    """
    import stripe

    try:
        event = client().construct_event(body, signature, settings.STRIPE_WEBHOOK_SECRET)
    except stripe.SignatureVerificationError as error:
        raise ValueError("Not signed by Stripe") from error
    found = event.data.object.to_dict()
    number = (found.get("metadata") or {}).get("order", "")
    is_paid = found.get("payment_status") == "paid"
    return event.type, number, found.get("id"), found.get("payment_intent") if is_paid else None


@register(Tags.security, deploy=True)
def check_keys(app_configs, **kwargs):
    if not is_real():
        return [Error("Without STRIPE_SECRET_KEY nobody can pay.", id="shop.E001")]
    found = []
    if not settings.STRIPE_WEBHOOK_SECRET:
        found.append(
            Warning(
                "Without STRIPE_WEBHOOK_SECRET we miss payments of people who don’t come back.",
                hint="Point Stripe at /payments/stripe/ and set the secret it shows.",
                id="shop.W001",
            )
        )
    if settings.DEBUG and "_live_" in settings.STRIPE_SECRET_KEY:
        found.append(Warning("This is a key for real money, and DEBUG is on.", id="shop.W002"))
    return found
