"""What's on offer, and what a basket costs. Nothing here changes anything."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from hashlib import sha256

from .models import Batch, Product, Zone

BOX = 200  # Grams, for the box and what's around the bottles.


@dataclass
class Offer:
    """``kind`` is "now", "advance" (it can be ordered before it's bottled), "soon" or "gone"."""

    kind: str = "gone"
    left: int = 0
    of: int = 0  # Out of so many.
    due: date | None = None
    batches: list = field(default_factory=list)

    @property
    def can_order(self):
        return self.kind in ("now", "advance")

    @property
    def level(self):
        """How full the bottle is drawn, in percent. The last one can still be seen."""
        return max(round(100 * self.left / self.of), 5) if self.left else 0


def offers(products):
    """{product: Offer}"""
    batches = defaultdict(list)
    for batch in Batch.objects.on_offer().filter(product__in=products).select_related("product"):
        batches[batch.product_id].append(batch)
    return {product: make_offer(batches[product.pk]) for product in products}


def make_offer(batches):
    planned = [b for b in batches if b.status == Batch.Status.PLANNED]
    for kind, some in [
        ("now", [b for b in batches if b.status == Batch.Status.ON_SALE and b.left]),
        # Never two dates in one line of a basket, so only the first of them.
        ("advance", [b for b in planned if b.left][:1]),
    ]:
        if some:
            return Offer(
                kind,
                sum(b.left for b in some),
                sum(b.for_sale for b in some),
                some[0].due if kind == "advance" else None,
                some,
            )
    return Offer("soon", due=planned[0].due) if planned else Offer()


@dataclass
class Item:
    """One line of a basket. ``pieces`` are pairs of a batch and how many from it."""

    key: str
    product: Product
    text: str
    wanted: int
    quantity: int
    offer: Offer
    pieces: list
    problem: str = ""

    @property
    def sum(self):
        return self.quantity * self.product.price


@dataclass
class Quote:
    items: list
    country: object = None
    is_pickup: bool = False
    shipping: Decimal | None = None
    problem: str = ""

    @property
    def goods(self):
        return sum((item.sum for item in self.items), Decimal(0))

    @property
    def total(self):
        return self.goods + (self.shipping or 0)

    @property
    def count(self):
        return sum(item.quantity for item in self.items)

    @property
    def due(self):
        """Everything goes out together, so when the last of it is bottled."""
        return max((i.offer.due for i in self.items if i.quantity and i.offer.due), default=None)

    @property
    def is_mixed(self):
        return len({item.offer.kind for item in self.items if item.quantity}) > 1

    @property
    def missing(self):
        """How much more it takes for free shipping."""
        free_from = self.country.zone.free_from if self.country else None
        if free_from is None or not self.shipping:
            return None
        return free_from - self.goods

    @property
    def can_order(self):
        return bool(self.count) and self.shipping is not None

    @property
    def seen(self):
        """Stands for all that people agree to. If it's another one when they order, they look again."""
        facts = [
            (i.product.pk, i.text, i.quantity, i.product.price, i.offer.kind, i.offer.due)
            for i in self.items
        ]
        facts += [self.shipping, self.is_pickup, self.country and self.country.pk]
        return sha256(repr(facts).encode()).hexdigest()


def quote(basket, country=None, is_pickup=False):
    """``basket`` is a list of dicts with key, product (its number), text and n."""
    products = Product.objects.public().in_bulk([entry["product"] for entry in basket])
    found = offers(list(products.values()))
    # What the entries before took, because two of them can be for the same product.
    pool = {p.pk: [[b, b.left] for b in offer.batches] for p, offer in found.items()}
    allowed = {p.pk: p.most for p in products.values()}
    items = []
    for entry in basket:
        product = products.get(entry["product"])
        if product is None:
            continue
        wanted, pieces, offer = entry["n"], [], found[product]
        needs = min(wanted, allowed[product.pk])
        for pair in pool[product.pk]:
            if (some := min(pair[1], needs)) > 0:
                pieces.append((pair[0], some))
                pair[1] -= some
                needs -= some
        got = sum(some for _, some in pieces)
        problem = ""
        if got < wanted:
            if got == allowed[product.pk]:
                problem = f"{product.most} per order at most, so that there’s some for others."
            elif not offer.can_order:
                problem = "Somebody took the last one. It’s sold out."
            else:
                problem = f"There {'is' if offer.left == 1 else 'are'} only {offer.left} left."
        allowed[product.pk] -= got
        text = entry["text"] if product.takes_text else ""
        items.append(Item(entry["key"], product, text, wanted, got, offer, pieces, problem))
    result = Quote(items, None if is_pickup else country, is_pickup)
    if is_pickup:
        result.shipping = Decimal(0)
    elif country and result.count:
        result.shipping = shipping(country.zone, items, result.goods)
        if result.shipping is None:
            result.problem = "That’s too heavy for one parcel. Please make two orders of it."
    return result


def shipping(zone: Zone, items, goods):
    """None if there's no price for something as heavy."""
    grams = BOX + sum(item.quantity * item.product.grams for item in items)
    rate = zone.rates.filter(up_to__gte=grams).order_by("up_to").first()
    if rate and zone.free_from is not None and goods >= zone.free_from:
        return Decimal(0)
    return rate and rate.price
