"""The basket. It's in the visitor's session, and holds nothing: bottles are held by an order."""

from django.utils.crypto import get_random_string

from shop.models import Country
from shop.stock import quote

MOST = 20  # Different things in one basket.
PICKUP = "pickup"


class Basket:
    def __init__(self, request):
        self.session = request.session

    @property
    def entries(self):
        return self.session.get("basket", [])

    @entries.setter
    def entries(self, entries):
        self.session["basket"] = [entry for entry in entries if entry["n"] > 0][:MOST]

    @property
    def to(self):
        """The code of a country, "pickup", or nothing yet."""
        return self.session.get("to", "")

    @to.setter
    def to(self, value):
        self.session["to"] = value

    @property
    def count(self):
        return sum(entry["n"] for entry in self.entries)

    def add(self, product, n, text=""):
        entries = [dict(entry) for entry in self.entries]
        for entry in entries:
            if entry["product"] == product.pk and entry["text"] == text:
                entry["n"] += n
                break
        else:
            key = get_random_string(8)
            entries.append({"key": key, "product": product.pk, "text": text, "n": n})
        self.entries = entries

    def quote(self):
        country = Country.objects.select_related("zone").filter(pk=self.to).first()
        return quote(self.entries, country, self.to == PICKUP)

    def settle(self, found):
        """Keeps only what can be had, once the customer has been told."""
        got = {item.key: item.quantity for item in found.items}
        entries = [{**entry, "n": got.get(entry["key"], 0)} for entry in self.entries]
        if entries != self.entries:
            self.entries = entries

    def fill_from(self, order):
        """An order that wasn't paid, back into the basket."""
        for line in order.lines.select_related("product"):
            self.add(line.product, line.quantity, line.text)
        self.to = PICKUP if order.is_pickup else order.country_id

    def empty(self):
        self.entries = []
