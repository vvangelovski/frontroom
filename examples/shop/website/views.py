import logging

from django.conf import settings
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from frontroom.forms import too_many
from shop import orders, payments
from shop.models import Notice, Order, Product
from shop.stock import offers

from .basket import Basket
from .forms import AddForm, CheckoutForm, NoticeForm, WhereForm

log = logging.getLogger(__name__)
SLOWLY = "That’s a lot at once. Try again in ten minutes."


@never_cache
def product(request, slug):
    found = get_object_or_404(Product.objects.public(), slug=slug)
    offer = offers([found])[found]
    data, status = request.POST or None, 200
    if offer.can_order:
        form = AddForm(data, product=found, offer=offer)
        if data and form.is_valid():
            Basket(request).add(found, form.cleaned_data["n"], form.cleaned_data.get("text", ""))
            return redirect("basket")
    else:
        form = NoticeForm(data)
        if data and too_many(request, "notice"):
            form.add_error(None, SLOWLY)
        if data and form.is_valid():
            # The same answer for an address that's on the list already.
            Notice.objects.get_or_create(product=found, email=form.cleaned_data["email"].lower())
            return redirect(f"{found.get_absolute_url()}?noted=1")
    if data:
        status = 422
    first = next(iter(offer.batches), None)
    context = {
        "product": found,
        "offer": offer,
        "form": form,
        "batch": first,
        "label": first.label() if first else found.label(),
        "address": settings.SHOP_ADDRESS,
        "is_noted": "noted" in request.GET and not offer.can_order,
    }
    return render(request, "website/product.html", context, status=status)


def read_number(text):
    return min(int(text), 99) if text.isascii() and text.isdigit() and len(text) < 6 else None


@never_cache
def basket(request):
    mine = Basket(request)
    if request.method == "POST":
        entries = []
        for entry in mine.entries:
            n = read_number(request.POST.get(f"n-{entry['key']}", ""))
            if request.POST.get("remove") == entry["key"]:
                n = 0
            entries.append({**entry, "n": entry["n"] if n is None else n})
        mine.entries = entries
        where = WhereForm(request.POST)
        if where.is_valid():
            mine.to = where.cleaned_data["to"]
        found = mine.quote()
        is_as_asked = found.can_order and not any(item.problem for item in found.items)
        return redirect("checkout" if "order" in request.POST and is_as_asked else "basket")
    found = mine.quote()
    unpaid = Order.objects.filter(code=request.session.get("order", ""), status="new").first()
    context = {
        "quote": found,
        "where": WhereForm(initial={"to": mine.to}),
        "is_changed": "changed" in request.GET,
        "unpaid": unpaid if unpaid and unpaid.is_held else None,
        "address": settings.SHOP_ADDRESS,
    }
    response = render(request, "website/basket.html", context)
    mine.settle(found)
    return response


@never_cache
def checkout(request):
    mine = Basket(request)
    found = mine.quote()
    if not found.can_order or any(item.problem for item in found.items):
        return redirect("basket")
    form = CheckoutForm(request.POST or None, is_pickup=found.is_pickup)
    if request.method == "POST":
        if too_many(request, "order"):
            form.add_error(None, SLOWLY)
        if form.is_valid():
            details = form.details()
            try:
                order = orders.place(
                    mine.entries,
                    request.POST.get("seen", ""),
                    found.country,
                    found.is_pickup,
                    **details,
                )
            except orders.Changed:
                # Their name and address are still in the form. The numbers are the new ones.
                found = mine.quote()
                if not found.can_order or any(item.problem for item in found.items):
                    return redirect("/basket/?changed=1")
                form = CheckoutForm(request.POST, is_pickup=found.is_pickup)
                form.add_error(
                    None,
                    "Something changed since you opened this page. Please look at your order again.",
                )
            else:
                mine.empty()
                request.session["order"] = order.code
                return go_and_pay(request, order)
    context = {"form": form, "quote": found, "address": settings.SHOP_ADDRESS}
    status = 422 if request.method == "POST" else 200
    return render(request, "website/checkout.html", context, status=status)


def go_and_pay(request, order):
    if not order.total:
        return redirect(orders.pay(order, "free"))
    try:
        return redirect(payments.start(order))
    except payments.Trouble:
        log.exception("No page to pay order %s", order.pk)
        return redirect(f"{order.get_absolute_url()}?trouble=1")


def find(code):
    return get_object_or_404(
        Order.objects.prefetch_related("lines__product", "lines__batch", "refunds"), code=code
    )


@never_cache
def order(request, code):
    found = find(code)
    problem = "trouble" in request.GET and found.status == "new"
    status = 200
    if request.method == "POST":
        try:
            if "pay" in request.POST and payments.can_start(found):
                return redirect(payments.start(found))
            if "change" in request.POST and found.status in ("new", "expired"):
                found = orders.give_up(found)
                if found.status != "expired":
                    return redirect(found)  # It was paid after all.
                Basket(request).fill_from(found)
                return redirect("basket")
            if "cancel" in request.POST:
                return redirect(orders.cancel(found, by_customer=True))
            return redirect(found)
        except payments.Trouble:
            log.exception("Trouble with the payment of order %s", found.pk)
            problem, status = True, 422
        except orders.NotNow:
            return redirect(f"{found.get_absolute_url()}?late=1")
    context = {
        "order": found,
        "can_pay": payments.can_start(found),
        "closes": found.held_until - (payments.HOLD - payments.CLOSES),
        "is_trouble": problem,
        "is_late": "late" in request.GET,
        "address": settings.SHOP_ADDRESS,
        "refund": found.refunds.first(),
    }
    return render(request, "website/order.html", context, status=status)


@never_cache
def paid(request, code):
    """Back from Stripe. We ask it ourselves, because its message may still be on the way."""
    found = find(code)
    if found.status in ("new", "expired"):
        try:
            if payment := payments.look(found):
                orders.pay(found, payment)
        except payments.Trouble:
            log.exception("Can’t ask about order %s", found.pk)
    return redirect(found)


@never_cache
def pretend(request, code):
    """In the place of Stripe, on a computer of your own."""
    if payments.is_real() or not settings.DEBUG:
        raise Http404
    found = find(code)
    if found.status != "new":
        return redirect(found)
    if request.method == "POST":
        if "yes" in request.POST:
            found = orders.pay(found, found.session or "pretend")
        return redirect(found)
    return render(request, "website/pretend.html", {"order": found})


@csrf_exempt  # It comes from Stripe and is signed.
@require_POST
def stripe_message(request):
    if not payments.is_real():
        raise Http404
    try:
        signature = request.headers.get("Stripe-Signature", "")
        kind, number, session, payment = payments.read_message(request.body, signature)
    except ValueError:
        return HttpResponseBadRequest()
    if kind.startswith("checkout.session."):
        found = Order.objects.filter(pk=number).first() if number.isdigit() else None
        # Other things may be sold with the same account.
        if found:
            if payment:
                orders.pay(found, payment)
            elif kind == "checkout.session.expired" and session == found.session:
                orders.expire(found)
    return HttpResponse()
