import random
from datetime import date, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from frontroom.seeding import check_debug, make_group, make_user
from salon.models import QUARTER, Booking, Hours, Service, Stylist, TimeOff
from salon.times import Plan, able, at, offered

SERVICES = [
    (
        "Wash and cut",
        "1cut",
        45,
        38,
        False,
        "Any length. Comes with a proper look at how it grows.",
    ),
    ("Dry cut", "1cut", 30, 28, False, "For curls, and for people in a hurry."),
    ("Clipper cut", "1cut", 30, 22, False, "One or two lengths, neck and ears tidied."),
    ("Fringe trim", "1cut", 15, 8, False, "Between two cuts, so you can see again."),
    ("Children under 12", "1cut", 30, 20, False, "The chair goes up and down on request."),
    ("Roots", "2colour", 90, 62, True, "Up to three centimetres of regrowth."),
    ("All over colour", "2colour", 120, 85, True, "One shade, roots to ends, and a blow-dry."),
    ("Highlights", "2colour", 150, 110, True, "In foils, with a toner and a cut of the ends."),
    ("Blow-dry", "3care", 30, 24, False, "Washed, dried and finished with a round brush."),
    ("Scalp treatment", "3care", 45, 35, False, "For dry or itchy scalps. No scent."),
]
CUTS = [s[0] for s in SERVICES if s[1] == "1cut"]
COLOUR = [s[0] for s in SERVICES if s[1] == "2colour"]
CARE = [s[0] for s in SERVICES if s[1] == "3care"]
STYLISTS = [
    ("Ivo Marques", "Short hair, clippers and beards that want to become hair.", [*CUTS, "Blow-dry"], [1, 2, 3, 4, 5]),
    ("Marta Lind", "Colour, mostly. She’ll talk you out of black.", [*COLOUR, *CARE, "Wash and cut", "Fringe trim"], [0, 1, 2, 3, 4]),
    ("Sunny Adeyemi", "Curls, cut dry, the way they’re worn.", CUTS + CARE, [0, 2, 3, 4, 5]),
    ("Bea Rocha", "Highlights and long hair. The patient one.", COLOUR + CUTS + CARE, [0, 1, 3, 4, 5]),
]  # fmt: skip
CUSTOMERS = [
    "Gustav Holm", "Leila Farouk", "Tom Okonkwo", "Ines Prado", "Hanna Weiss", "Rui Teles",
    "Carla Nunes", "Peter Janda", "Amira Said", "Joana Reis", "Lukas Brandt", "Mei Tanaka",
    "Emil Sand", "Yara Lopes", "Paul Greco", "Marit Vik", "Zeca Pinto", "Ruth Adler",
    "Omar Haddad", "Clara Bosch", "Nils Falk", "Vera Antunes", "Theo Blanc", "Ana Quintas",
    "Iris Novak", "Hugo Melo", "Dora Lakatos", "Finn Costello", "Lia Romano", "Said Amrani",
    "Olga Petrova", "Dinis Faria", "Sofie Dahl", "Nadia Costa", "Bram de Wit", "Alice Moreau",
]  # fmt: skip


class Command(BaseCommand):
    help = "Fill the salon, around today. Makes accounts for staff and two customers."

    @transaction.atomic
    def handle(self, **options):
        check_debug()
        if Service.objects.exists():
            raise CommandError("There are services already.")
        make_group(
            "Front desk",
            {
                "salon.booking": "view add change run cancel see_every",
                "salon.stylist": "view change",
                "salon.hours": "view add change delete",
                "salon.timeoff": "view add change delete",
                "salon.service": "view",
            },
        )
        make_group("Stylists", {"salon.booking": "view run"})
        make_user("admin", "Ada Admin", superuser=True)
        make_user("desk", "Dora Desk", ["Front desk"], staff=True)
        ivo = make_user("ivo", "Ivo Marques", ["Stylists"], staff=True)

        services = {}
        for name, group, minutes, price, is_from, about in SERVICES:
            services[name] = Service.objects.create(
                name=name, slug=slugify(name), group=group, minutes=minutes,
                price=price, is_from=is_from, about=about,
            )  # fmt: skip
        Service.objects.create(
            name="Keratin trial", slug="keratin-trial", group="3care", minutes=60, price=1,
            is_listed=False,
        )  # fmt: skip
        for number, (name, about, does, days) in enumerate(STYLISTS):
            stylist = Stylist.objects.create(
                name=name, slug=slugify(name), about=about, phone=f"555 01{number}7"
            )
            stylist.services.set(services[s] for s in does)
            for day in days:
                late = 2 if day == 3 else 0  # Thursdays are long.
                for starts, ends in [(time(9), time(12, 30)), (time(13), time(17 + late, 30))]:
                    Hours.objects.create(stylist=stylist, weekday=day, starts=starts, ends=ends)
        Stylist.objects.filter(name="Ivo Marques").update(user=ivo)
        trainee = Stylist.objects.create(name="Kit Trainee", slug="kit-trainee", is_listed=False)
        trainee.services.set([services["Blow-dry"]])

        today = timezone.localdate()
        self.add_time_off(today)
        self.add_bookings(today, services)
        self.add_customers(today, services["Dry cut"])
        self.stdout.write("Added the salon, and the accounts admin, desk, ivo, nora and tomas.")

    def add_customers(self, today, service):
        """Two with an account: nora has two bookings, and tomas has one."""
        first, last = today + timedelta(days=3), today + timedelta(days=30)
        days = [d for d in offered(service, able(service), first, last).values() if len(d) > 4]
        for username, name, count in [("nora", "Nora Field", 2), ("tomas", "Tomas Berg", 1)]:
            user = make_user(username, name)
            for _ in range(count):
                start, stylists = list(days.pop(0).items())[2]
                Booking.objects.create(
                    service=service,
                    stylist=stylists[0],
                    starts=start,
                    name=name,
                    email=user.email,
                    customer=user,
                    is_online=True,
                    note="Always pays in coins.",
                )

    def add_time_off(self, today):
        new_year = date(today.year + 1, 1, 1)
        TimeOff.objects.create(
            starts=at(new_year, time()),
            ends=at(new_year + timedelta(days=1), time()),
            reason="New Year’s Day",
        )
        day = today + timedelta(days=3)
        TimeOff.objects.create(
            stylist=Stylist.objects.get(name="Marta Lind"),
            starts=at(day, time(13)),
            ends=at(day, time(19)),
            reason="Root canal",
        )

    def add_bookings(self, today, services):
        """The same ones each time for the same day: about two thirds full, and less later."""
        dice = random.Random(9)  # noqa: S311
        now = timezone.now()
        stylists = list(Stylist.objects.public().prefetch_related("services"))
        first, last = today - timedelta(days=7), today + timedelta(days=21)
        plan = Plan(stylists, first, last)
        for number in range((last - first).days + 1):
            day = first + timedelta(days=number)
            # Nobody comes twice on one day.
            names = dice.sample(CUSTOMERS, len(CUSTOMERS))
            full = 0.75 if day <= today + timedelta(days=2) else 0.4
            for stylist in stylists:
                able = list(stylist.services.all())
                open_ = plan.open(stylist, day)
                quarter = min(open_, default=None)
                while quarter and quarter <= max(open_):
                    service = dice.choice(able)
                    needs = [quarter + QUARTER * n for n in range(service.minutes // 15)]
                    if not names or dice.random() > full or not open_.issuperset(needs):
                        quarter += QUARTER * dice.choice([1, 2])
                        continue
                    self.add_booking(dice, names.pop(), service, stylist, quarter, now)
                    quarter = needs[-1] + QUARTER

    def add_booking(self, dice, name, service, stylist, starts, now):
        ends = starts + QUARTER * (service.minutes // 15)
        status = Booking.Status.BOOKED
        if ends <= now:
            status = dice.choices(["done", "missed", "cancelled"], [18, 1, 1])[0]
        elif starts <= now:
            status = Booking.Status.ARRIVED
        Booking.objects.create(
            service=service,
            stylist=stylist,
            starts=starts,
            name=name,
            email=f"{slugify(name).replace('-', '.')}@example.com",
            phone=f"555 02{dice.randrange(10, 99)}",
            note=dice.choice([""] * 6 + ["Sensitive to ammonia.", "Likes it quiet."]),
            is_online=dice.random() < 0.6,
            status=status,
        )
