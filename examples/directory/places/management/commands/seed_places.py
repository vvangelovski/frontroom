from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify

from frontroom.seeding import check_debug, make_group, make_user
from places.models import Kind, Place

KINDS = ["Bicycles", "Clothes", "Electronics", "Furniture", "Shoes", "Watches"]
# All made up. The streets are real, and none of these are there.
PLACES = [
    (
        "Two Wheels Up",
        ["Bicycles"],
        "Punctures while you wait, frames by Friday.",
        "Orce Nikolov",
        "Debar Maalo",
        41.9989,
        21.4204,
    ),
    (
        "The Patient Cobbler",
        ["Shoes"],
        "New soles for boots that have earned them.",
        "Podgragje",
        "Old Bazaar",
        42.0009,
        21.4365,
    ),
    (
        "Needle and Thread",
        ["Clothes"],
        "Zips, hems and coats that need to fit someone else.",
        "Mitropolit Teodosij Gologanov",
        "Centar",
        41.9912,
        21.4236,
    ),
    (
        "Second Current",
        ["Electronics"],
        "Radios, lamps and anything with a plug.",
        "Partizanska",
        "Karpoš",
        42.0040,
        21.3995,
    ),
    (
        "Tick",
        ["Watches", "Electronics"],
        "Mechanical watches first, batteries if you must.",
        "Bitpazarska",
        "Old Bazaar",
        42.0031,
        21.4387,
    ),
    (
        "Good Legs",
        ["Furniture"],
        "Chairs that wobble leave here standing straight.",
        "Jane Sandanski",
        "Aerodrom",
        41.9846,
        21.4585,
    ),
    (
        "Spoke and Stitch",
        ["Bicycles", "Clothes"],
        "Bags and saddles sewn, wheels trued.",
        "Ilindenska",
        "Karpoš",
        42.0016,
        21.4102,
    ),
]
WAITING = (
    "Quiet Fans",
    ["Electronics"],
    "Laptops that sound like a hairdryer.",
    "Vodnjanska",
    "Centar",
    None,
    None,
)


class Command(BaseCommand):
    help = "Fill the directory. Makes the accounts admin, editor and owner."

    @transaction.atomic
    def handle(self, **options):
        check_debug()
        if Place.objects.exists():
            raise CommandError("There are places already.")
        make_group(
            "Directory editor",
            {
                "places.place": "view add change delete publish",
                "places.kind": "view add change delete",
                "auth.user": "view",
            },
        )
        make_group("Owner", {"places.place": "view change", "places.kind": "view"})
        make_user("admin", "Ada Admin", superuser=True)
        make_user("editor", "Edita Petrova", ["Directory editor"], staff=True)
        owner = make_user("owner", "Oliver Ristov", ["Owner"], staff=True)
        kinds = {name: Kind.objects.create(name=name, slug=slugify(name)) for name in KINDS}
        for row in [*PLACES, WAITING]:
            name, of, summary, street, area, lat, lng = row
            place = Place.objects.create(
                name=name,
                slug=slugify(name),
                summary=summary,
                description="Come by, or call first if it’s heavy.",
                street=f"{street} {12 + len(name)}",
                area=area,
                latitude=lat,
                longitude=lng,
                hours="Monday to Friday 9:00 to 18:00\nSaturday 9:00 to 13:00",
                phone=f"+389 2 555 01{len(name):02}",
                status="submitted" if row is WAITING else "published",
                owner=owner if name == "Two Wheels Up" else None,
                sent_by="somebody@example.com" if row is WAITING else "",
            )
            place.kinds.set([kinds[kind] for kind in of])
        self.stdout.write("Added the places, and the accounts admin, editor and owner.")
