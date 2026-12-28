import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from frontroom.seeding import check_debug, make_group, make_user
from shop.models import (
    Batch,
    Country,
    Ingredient,
    Notice,
    Order,
    OrderLine,
    Product,
    Rate,
    RecipeLine,
    Refund,
    Zone,
)
from shop.stock import shipping

# Name: the allergen that it is or has in it.
ALLERGENS = {
    "celery": "celery",
    "mustard seeds": "mustard",
    "Worcester sauce": "fish",
    "white wine": "sulphites",
}
# name, what it is, heat, colour, price, most, about, recipe in grams; * shows the percentage
PRODUCTS = [
    (
        "Green Alibi", "Tomatillo and jalapeño sauce", 1, "#7f9f24", "7.50", 6,
        "Sharp, green and polite. Good on eggs, tacos and anything fried. The one to give to people "
        "who say they don’t like hot sauce.",
        {"tomatillos*": 9200, "jalapeño chillies*": 2600, "cider vinegar": 2100, "onions": 1500, "coriander": 420, "salt": 310, "garlic": 260},
    ),
    (
        "Orange Alert", "Carrot and habanero sauce", 2, "#f07c12", "7.50", 6,
        "Roast carrots do most of the talking. Then the habanero remembers something it wanted to say.",
        {"carrots*": 8800, "cider vinegar": 3300, "onions": 1700, "habanero chillies*": 640, "ginger": 380, "salt": 320},
    ),
    (
        "Burnt Onion", "Roast onion sauce with chilli", 2, "#5c2e12", "8.00", 6,
        "Onions, four hours in the oven, and longer than anybody told us to. For burgers and cheese on toast.",
        {"onions*": 10400, "malt vinegar": 2100, "Worcester sauce": 900, "chillies*": 700, "celery": 500, "sugar": 450, "salt": 290},
    ),
    (
        "Smoke Break", "Smoked chilli and tomato sauce", 3, "#b32b12", "8.50", 6,
        "Chillies smoked over beech, tomatoes, and little else. Everybody’s second bottle.",
        {"tomatoes*": 9900, "smoked chillies*": 1900, "cider vinegar": 1800, "onions": 1100, "salt": 330, "garlic": 300},
    ),
    (
        "Pineapple Incident", "Pineapple and Scotch bonnet sauce with mustard", 4, "#f5c400", "9.00", 6,
        "We still don’t talk about the first batch. This one is sweet for exactly two seconds.",
        {"pineapple*": 9400, "Scotch bonnet chillies*": 1500, "white wine": 1300, "cider vinegar": 1200, "mustard seeds*": 480, "salt": 300},
    ),
    (
        "Beet It", "Beetroot and habanero sauce", 4, "#9c1450", "9.00", 6,
        "Earthy and very purple. It stains, in every sense. Try it with goat’s cheese.",
        {"beetroot*": 9000, "habanero chillies*": 1600, "red wine vinegar": 2000, "sugar": 500, "salt": 310},
    ),
    (
        "The Last Word", "Chilli sauce with blackcurrants", 5, "#4d0a12", "14.00", 2,
        "One chilli you’ll have read about, blackcurrants, and a small bottle for a reason. We can put a name "
        "on the label, for somebody who has earned it.",
        {"Carolina Reaper chillies*": 5200, "blackcurrants*": 4100, "cider vinegar": 2600, "salt": 320, "garlic": 200},
    ),
]  # fmt: skip
NUTRITION = {
    "Green Alibi": (151, 36, "0.6", "0.1", "5.4", "3.6", "1.1", "1.90"),
    "Orange Alert": (184, 44, "0.2", "0.0", "8.4", "6.1", "0.7", "2.10"),
}
# product, status, days from today, filled, kept back, in advance, sold already, on the website, note
BATCHES = [
    ("Green Alibi", "on_sale", -12, 120, 8, 0, 34, True, ""),
    ("Orange Alert", "on_sale", -41, 110, 6, 0, 98, True, "Three broken on the way to the shelf."),
    ("Burnt Onion", "on_sale", -75, 90, 2, 0, 88, True, "Ivan’s oven is too small for more."),
    ("Smoke Break", "on_sale", -60, 130, 4, 0, 126, True, ""),
    ("Beet It", "on_sale", -20, 100, 5, 0, 41, True, ""),
    ("The Last Word", "on_sale", -9, 48, 4, 0, 19, True, "Gloves. And the window open."),
    ("Pineapple Incident", "planned", 16, None, 0, 60, 22, True, "Pineapples come on the 11th."),
    ("Smoke Break", "planned", 37, None, 0, 0, 0, True, ""),
    ("Orange Alert", "planned", 51, None, 0, 40, 0, True, ""),
    ("Beet It", "planned", 80, None, 0, 0, 0, False, "Only if the farm has beetroot left."),
    ("Durian Trial", "planned", 30, None, 0, 0, 0, True, "Nobody must know."),
]
ZONES = [
    ("Slovenia", "1 to 2 working days", 45, {"SI": "Slovenia"}, [(1000, "3.60"), (2000, "4.40"), (5000, "5.90"), (10000, "8.50")]),
    (
        "Neighbours", "2 to 4 working days", 70,
        {"AT": "Austria", "HR": "Croatia", "HU": "Hungary", "IT": "Italy"},
        [(1000, "7.90"), (2000, "9.20"), (5000, "12.50"), (10000, "17.00")],
    ),
    (
        "Rest of the EU", "4 to 8 working days", None,
        {
            "BE": "Belgium", "BG": "Bulgaria", "CZ": "Czechia", "DK": "Denmark", "EE": "Estonia",
            "FI": "Finland", "FR": "France", "DE": "Germany", "GR": "Greece", "IE": "Ireland",
            "LV": "Latvia", "LT": "Lithuania", "LU": "Luxembourg", "NL": "Netherlands", "PL": "Poland",
            "PT": "Portugal", "RO": "Romania", "SK": "Slovakia", "ES": "Spain", "SE": "Sweden",
        },
        [(1000, "11.50"), (2000, "13.80"), (5000, "18.50")],
    ),
]  # fmt: skip
PEOPLE = [
    ("Neža Hribar", "Maribor", "2000", "SI"), ("Anton Vidmar", "Ptuj", "2250", "SI"),
    ("Klara Bizjak", "Ljubljana", "1000", "SI"), ("Luka Zorko", "Celje", "3000", "SI"),
    ("Petra Koren", "Koper", "6000", "SI"), ("Matic Rozman", "Kranj", "4000", "SI"),
    ("Greta Steiner", "Graz", "8010", "AT"), ("Paolo Ferri", "Udine", "33100", "IT"),
    ("Ivana Babić", "Zagreb", "10000", "HR"), ("Dóra Kiss", "Pécs", "7621", "HU"),
    ("Jonas Weber", "Leipzig", "04109", "DE"), ("Amélie Roux", "Lyon", "69002", "FR"),
    ("Sanne Visser", "Utrecht", "3511", "NL"), ("Tomás Silva", "Porto", "4000-001", "PT"),
]  # fmt: skip
NAMES = ["Uncle Drago", "The Boss", "Maja", "Table 9"]


class Command(BaseCommand):
    help = "Fill the shop, around today. Makes the accounts admin, maker and packer."

    @transaction.atomic
    def handle(self, **options):
        check_debug()
        if Product.objects.exists():
            raise CommandError("There are products already.")
        self.dice = random.Random(4)  # noqa: S311
        self.today = timezone.localdate()
        self.add_people()
        self.add_products()
        for name, takes, free_from, countries, rates in ZONES:
            zone = Zone.objects.create(name=name, takes=takes, free_from=free_from)
            Country.objects.bulk_create(
                Country(code=code, name=country, zone=zone) for code, country in countries.items()
            )
            Rate.objects.bulk_create(Rate(zone=zone, up_to=up_to, price=p) for up_to, p in rates)
        for batch in sorted(BATCHES, key=lambda batch: batch[2]):
            self.add_batch(*batch)
        for number, name in enumerate(["Smoke Break"] * 9 + ["Burnt Onion"] * 5):
            Notice.objects.create(product=self.products[name], email=f"waiting{number}@example.com")
        self.stdout.write("Added the shop, and the accounts admin, maker and packer.")

    def add_people(self):
        everything = "view add change delete"
        make_group(
            "Makers",
            {
                "shop.product": everything,
                "shop.recipeline": everything,
                "shop.ingredient": everything,
                "shop.batch": f"{everything} sell",
                "shop.order": "view change send refund",
                "shop.orderline": "view",
                "shop.refund": "view",
                "shop.notice": "view delete",
                "shop.zone": everything,
                "shop.rate": everything,
                "shop.country": everything,
            },
        )
        make_group(
            "Packers",
            {"shop.order": "view send", "shop.orderline": "view", "shop.batch": "view"},
        )
        make_user("admin", "Ada Admin", superuser=True)
        make_user("maker", "Mira Maker", ["Makers"], staff=True)
        make_user("packer", "Pavel Packer", ["Packers"], staff=True)

    def add_products(self):
        self.products = {}
        ingredients = {}
        for name, kind, heat, colour, price, most, about, recipe in PRODUCTS:
            product = Product.objects.create(
                name=name, slug=slugify(name), kind=kind, heat=heat, colour=colour, price=Decimal(price),
                most=most, about=about, takes_text=most == 2, may_contain="traces of sesame",
                **dict(zip(Product.NUTRITION, NUTRITION.get(name, []), strict=False)),
            )  # fmt: skip
            self.products[name] = product
            for text, grams in recipe.items():
                what = text.rstrip("*")
                if what not in ingredients:
                    ingredients[what] = Ingredient.objects.create(
                        name=what, allergen=ALLERGENS.get(what, "")
                    )
                RecipeLine.objects.create(
                    product=product,
                    ingredient=ingredients[what],
                    grams=grams,
                    is_shown=text != what,
                )
        self.products["Durian Trial"] = Product.objects.create(
            name="Durian Trial", slug="durian-trial", kind="Durian sauce", price=1, is_listed=False
        )

    def add_batch(self, name, status, days, made, kept_back, in_advance, sold, announced, note):
        product = self.products[name]
        day = self.today + timedelta(days=days)
        batch = Batch.objects.create(
            product=product, status=status, due=day, made=made, kept_back=kept_back,
            in_advance=in_advance, is_announced=announced, note=note,
            best_before=day + timedelta(days=420) if made else None,
            printed=product.label() if made else None,
        )  # fmt: skip
        now = timezone.now()
        while sold > 0:
            quantity = min(self.dice.choice([1, 1, 2, 2, 3, 4]), sold, product.most)
            sold -= quantity
            # Those since the last trip to the post office are still to pack.
            age = self.dice.uniform(0.05, max(-days, 6) - 0.5)
            created = now - timedelta(days=age)
            text = self.dice.choice(["", *NAMES]) if product.takes_text else ""
            self.add_order(batch, quantity, text, created, age > 1.5 and status == "on_sale")

    def add_order(self, batch, quantity, text, created, is_sent):
        name, city, postcode, code = self.dice.choice(PEOPLE)
        country = Country.objects.select_related("zone").get(pk=code)
        product = batch.product
        is_pickup = city == "Maribor" and self.dice.random() < 0.6
        goods = quantity * product.price
        item = type("Item", (), {"quantity": quantity, "product": product})
        cost = 0 if is_pickup else shipping(country.zone, [item], goods)
        order = Order.objects.create(
            status="sent" if is_sent else "paid", name=name, is_pickup=is_pickup,
            email=f"{slugify(name).replace('-', '.')}@example.com",
            street="" if is_pickup else f"{self.dice.randrange(1, 90)} Example Street",
            postcode="" if is_pickup else postcode, city="" if is_pickup else city,
            country=None if is_pickup else country,
            shipping=cost, total=goods + cost, created=created, held_until=created, paid=created,
            sent=created + timedelta(days=1) if is_sent else None, payment="made up",
        )  # fmt: skip
        OrderLine.objects.create(
            order=order,
            product=product,
            batch=batch,
            quantity=quantity,
            price=product.price,
            text=text,
        )
        if is_sent and self.dice.random() < 0.02:
            order.status = "refunded"
            order.save()
            Refund.objects.create(
                order=order,
                payment="made up",
                amount=order.total,
                done=order.sent,
                reason="Refunded after sending",
            )
