from datetime import time, timedelta
from random import Random

from django.contrib.auth.models import Group, Permission, User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from dining import service
from dining.models import (
    BasketLine,
    Branch,
    Dish,
    Hours,
    MenuItem,
    Order,
    OrderLine,
    Section,
    Sitting,
    Table,
)
from frontroom.seeding import check_debug, make_group, make_user

# Name, description, price, contains, v for vegetarian, V for vegan, h for hot, f for favourite.
MENU = {
    "To start": [
        (
            "Ajvar and bread",
            "Red peppers roasted over wood and stirred for three hours.",
            3.8,
            "gluten",
            "Vf",
        ),
        ("White cheese", "From sheep’s milk, with olive oil and oregano.", 4.2, "milk", "v"),
        ("Bean soup", "White beans, dried pepper and mint.", 4.5, "celery", "V"),
        (
            "Roasted garlic peppers",
            "Long green ones, with garlic and vinegar. One in five bites back.",
            4.0,
            "",
            "Vh",
        ),
    ],
    "Salads": [
        ("Shopska", "Tomato, cucumber, onion and a snow of white cheese.", 4.8, "milk", "vf"),
        ("Tomato and hot pepper", "For people who say that they like it hot.", 4.4, "", "Vh"),
        ("Cabbage and carrot", "Cut thin, with lemon.", 3.4, "", "V"),
    ],
    "From the grill": [
        ("Ten kebapi", "Beef and lamb, with chopped onion, bread and ajvar.", 7.9, "gluten", "f"),
        ("Five kebapi", "The same, for a smaller hunger.", 4.9, "gluten", ""),
        ("Pork neck", "Two thick slices, with roasted potatoes.", 9.6, "", ""),
        ("Chicken on a stick", "Marinated in yoghurt and dried pepper.", 8.4, "milk", ""),
        (
            "Stuffed patty",
            "Beef, with melted cheese and hot pepper inside.",
            9.2,
            "milk, gluten",
            "h",
        ),
    ],
    "From the clay pot": [
        ("Baked beans", "White beans, onion and dried peppers, brown on top.", 6.8, "", "Vf"),
        ("Pork with leek", "Four hours in the oven.", 9.4, "celery", ""),
        ("Stuffed peppers", "Rice, mushrooms and walnuts in long peppers.", 7.6, "nuts", "Vf"),
    ],
    "Sweet": [
        ("Three-milk cake", "Wet sponge with caramel on top.", 4.2, "milk, eggs, gluten", "vf"),
        ("Baked apple", "Filled with walnuts and honey.", 3.9, "nuts", "v"),
    ],
    "Drinks": [
        ("Yoghurt", "Thin, salted and cold.", 1.8, "milk", "v"),
        ("Water with bubbles", "Half a litre.", 1.9, "", "V"),
        ("Elderflower lemonade", "Made here.", 2.8, "", "V"),
        ("Draught beer", "Half a litre.", 3.2, "gluten", "V"),
        ("Coffee", "Short and strong.", 1.6, "", "V"),
    ],
}
# For --restaurants, after the first two.
MORE = [
    "Market", "Bridge", "Old Post", "Lake", "University", "Tower", "Brewery", "Hill", "Garden Street",
    "Airport", "Theatre", "North Gate", "Riverside", "Stadium", "Museum", "Clock Square", "Park",
    "Hospital", "Quarry", "Railway Yard", "Fountain", "South Gate", "Orchard", "Lighthouse", "Vineyard",
    "Spa", "Library", "Court", "Castle", "Springs",
]  # fmt: skip
WAITER = {"dining.order": "view", "dining.sitting": "view", "dining.table": "view serve"}


class Command(BaseCommand):
    help = "Fill the two restaurants, with a week of orders and some guests at the tables now."

    def add_arguments(self, parser):
        parser.add_argument(
            "--restaurants",
            type=int,
            default=2,
            help=f"How many are open, from 2 to {len(MORE) + 2}.",
        )

    @transaction.atomic
    def handle(self, **options):
        check_debug()
        if not 2 <= options["restaurants"] <= len(MORE) + 2:
            raise CommandError(f"--restaurants goes from 2 to {len(MORE) + 2}.")
        if Branch.objects.exists():
            raise CommandError("There are restaurants already.")
        mill, station = self.make_branches()
        self.make_menu(mill, station)
        self.make_people(mill, station)
        more = self.make_more(options["restaurants"] - 2)
        self.make_past([mill, station, *more])
        self.make_now(mill, station)
        self.stdout.write(
            f"Added {2 + len(more)} restaurants, their menu, tables, orders and staff."
        )

    def make_branches(self):
        mill = Branch.objects.create(
            name="Old Mill",
            slug="old-mill",
            about="Thick walls, a big grill and a garden by the water.",
            address="Mill Lane 4",
            phone="02 555 0140",
        )
        station = Branch.objects.create(
            name="Station",
            slug="station",
            about="Small and quick, beside platform one. It never closes.",
            address="Station Square 1",
            phone="02 555 0141",
            pickup_minutes=15,
        )
        Branch.objects.create(
            name="Harbour", slug="harbour", address="Not signed yet", is_listed=False
        )
        for day in range(7):
            late = day in (4, 5)
            Hours.objects.create(
                branch=mill, weekday=day, opens=time(11), closes=time(1) if late else time(23)
            )
            Hours.objects.create(branch=station, weekday=day, opens=time(0), closes=time(0))
        for name in range(1, 9):
            Table.objects.create(branch=mill, name=str(name), seats=2 if name < 4 else 4)
        for name in ("Garden 1", "Garden 2"):
            Table.objects.create(branch=mill, name=name, seats=6)
        for name in range(1, 6):
            Table.objects.create(branch=station, name=str(name), seats=2)
        return mill, station

    def make_more(self, count):
        """The way head office would: a name, hours, tables, and the whole menu at once."""
        found = []
        for number, name in enumerate(MORE[:count], 1):
            branch = Branch.objects.create(
                name=name,
                slug=slugify(name),
                address=f"{name} Road {number}",
                phone=f"02 555 02{number:02}",
            )
            Hours.objects.bulk_create(
                Hours(branch=branch, weekday=day, opens=time(10), closes=time(22))
                for day in range(7)
            )
            for table in range(1, 9):
                Table.objects.create(branch=branch, name=str(table))
            service.fill_menu(branch)
            found.append(branch)
        return found

    def make_menu(self, mill, station):
        not_at_station = {"Pork with leek", "Pork neck", "Baked apple"}
        for place, (title, dishes) in enumerate(MENU.items()):
            section = Section.objects.create(name=title, slug=slugify(title), position=place)
            for position, (name, about, price, contains, marks) in enumerate(dishes):
                dish = Dish.objects.create(
                    section=section,
                    name=name,
                    about=about,
                    price=str(price),
                    contains=contains,
                    diet="vegan" if "V" in marks else "vegetarian" if "v" in marks else "",
                    is_hot="h" in marks,
                    is_favourite="f" in marks,
                    position=position,
                )
                MenuItem.objects.create(branch=mill, dish=dish)
                if name not in not_at_station:
                    own = "2.10" if name == "Coffee" else None
                    MenuItem.objects.create(branch=station, dish=dish, own_price=own)
        soon = Dish.objects.create(
            section=section, name="Quince brandy", price="3.50", is_listed=False
        )
        MenuItem.objects.create(branch=mill, dish=soon)
        MenuItem.objects.filter(dish__name="Baked apple").update(is_sold_out=True)

    def make_people(self, mill, station):
        make_group(
            "Head office",
            {
                "dining.branch": "view add change",
                "dining.hours": "view add change delete",
                "dining.section": "view add change delete",
                "dining.dish": "view add change delete",
                "dining.menuitem": "view add change delete sell_out",
                "dining.table": "view add change delete serve",
                "dining.order": "view cook cancel",
                "dining.orderline": "view",
                "dining.sitting": "view",
            },
        )
        make_group(
            "Manager",
            {
                "dining.branch": "view change",
                "dining.hours": "view add change delete",
                "dining.dish": "view",
                "dining.menuitem": "view add change delete sell_out",
                "dining.table": "view add change delete serve",
                "dining.order": "view cook cancel",
                "dining.orderline": "view",
                "dining.sitting": "view",
            },
        )
        make_group(
            "Waiter",
            {**WAITER, "dining.order": "view cancel", "dining.orderline": "view"},
        )
        make_group("Cook", {"dining.menuitem": "view sell_out", "dining.order": "cook"})
        everywhere = Permission.objects.get(codename="all_branches")
        takings = Permission.objects.get(codename="view_takings")
        Group.objects.get(name="Head office").permissions.add(everywhere, takings)
        Group.objects.get(name="Manager").permissions.add(takings)

        make_user("admin", "Ada Admin", superuser=True)
        make_user("office", "Olga Office", ["Head office"], staff=True)
        for branch, start in ((mill, "mill"), (station, "station")):
            branch.staff.add(
                make_user(f"{start}-manager", f"Mira {branch.name}", ["Manager"], staff=True),
                make_user(f"{start}-waiter", f"Wim {branch.name}", ["Waiter"], staff=True),
                make_user(f"{start}-cook", f"Cem {branch.name}", ["Cook"], staff=True),
            )

    def make_past(self, branches):
        """The same week each time, always up to yesterday."""
        random = Random(4)  # noqa: S311
        today = timezone.localdate()
        noon = timezone.localtime().replace(hour=12, minute=0, second=0, microsecond=0)
        for branch in branches:
            items = list(MenuItem.objects.public().filter(branch=branch))
            tables = list(branch.tables.all())
            for back in range(7, 0, -1):
                minutes = sorted(random.sample(range(600), random.randint(9, 16)))
                for number, minute in enumerate(minutes, 1):
                    at = noon - timedelta(days=back) + timedelta(minutes=minute)
                    done = at + timedelta(minutes=random.randint(20, 45))
                    table = random.choice([*tables, None])
                    sitting = table and Sitting.objects.create(
                        table=table, opened=at, closed=done + timedelta(minutes=30)
                    )
                    order = Order.objects.create(
                        branch=branch,
                        sitting=sitting,
                        day=today - timedelta(days=back),
                        number=number,
                        status="done",
                        name="" if table else random.choice(["Noor", "Sam", "Gita", "Bo"]),
                        phone="" if table else "070 555 012",
                        pickup_at=None if table else done,
                        created=at,
                        start_by=at,
                        ready=done,
                        done=done,
                    )
                    for item in random.sample(items, random.randint(1, 4)):
                        OrderLine.objects.create(
                            order=order,
                            dish=item.dish,
                            name=item.dish.name,
                            price=item.price_here,
                            quantity=random.choice([1, 1, 2, 3]),
                        )

    def make_now(self, mill, station):
        """Through the same functions as real guests and staff, so the rules hold here too."""
        waiter = User.objects.get(username="mill-waiter")
        boss = User.objects.get(username="mill-manager")
        for name in ("2", "4", "Garden 1"):
            service.open_table(mill.tables.get(name=name), waiter)
        self.order(mill, "2", [("Shopska", 2, ""), ("Baked beans", 1, "")])
        sent = self.order(
            mill, "4", [("Ten kebapi", 2, "One without onion"), ("Draught beer", 2, "")]
        )
        service.move_order(sent, "cooking", boss)
        sent = self.order(mill, "4", [("Ajvar and bread", 1, "")])
        service.move_order(sent, "cooking", boss)
        service.move_order(sent, "ready", boss)
        service.call(mill.tables.get(name="Garden 1"), "waiter")
        boss = User.objects.get(username="station-manager")
        service.open_table(station.tables.get(name="1"), boss)
        self.order(station, "1", [("Five kebapi", 1, ""), ("Yoghurt", 1, "")])

    def order(self, branch, name, dishes):
        table = branch.tables.get(name=name)
        for dish, quantity, remark in dishes:
            BasketLine.objects.create(
                owner="seed",
                place=table.code,
                item=branch.menu.get(dish__name=dish),
                quantity=quantity,
                remark=remark,
            )
        return service.place_order(branch, "seed", table.code, sitting=service.open_sitting(table))
