from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from event.models import Room, Session, Speaker, Ticket, TicketKind
from frontroom.seeding import check_debug, make_group, make_user

SPEAKERS = {
    "Nora Lind": "Keeps a website from 1998 alive, on purpose.",
    "Emil Sorokin": "Writes documentation people finish reading.",
    "Tala Haddad": "Makes maps for places without addresses.",
    "Jonas Beck": "Runs a library, the kind with books.",
    "Mira Kostova": "Draws letters, and argues about commas.",
}
# Day, start, minutes, room, kind, title, speaker.
PROGRAMME = [
    (0, "09:00", 45, None, "break", "Doors open, coffee", None),
    (0, "09:45", 45, "Hall", "talk", "A page that loads on a bus", "Nora Lind"),
    (0, "10:45", 45, "Hall", "talk", "Words before boxes", "Emil Sorokin"),
    (0, "10:45", 90, "Studio", "workshop", "Draw your own alphabet", "Mira Kostova"),
    (0, "12:30", 60, None, "break", "Lunch", None),
    (0, "13:30", 45, "Hall", "talk", "Where the streets have no name", "Tala Haddad"),
    (0, "13:30", 90, "Studio", "workshop", "A website in one afternoon", "Nora Lind"),
    (0, "15:15", 45, "Hall", "talk", "What a library knows about links", "Jonas Beck"),
    (1, "09:30", 30, None, "break", "Coffee again", None),
    (1, "10:00", 45, "Hall", "talk", "The comma that cost a weekend", "Mira Kostova"),
    (1, "10:00", 120, "Studio", "workshop", "Map your own street", "Tala Haddad"),
    (1, "11:00", 45, "Hall", "talk", "Small forms, long lives", "Emil Sorokin"),
    (1, "12:30", 60, None, "break", "Lunch and goodbyes", None),
]


class Command(BaseCommand):
    help = "Fill the event, which starts today. Makes the accounts admin, organiser and door."

    @transaction.atomic
    def handle(self, **options):
        check_debug()
        if Session.objects.exists():
            raise CommandError("There’s a programme already.")
        every = "view add change delete"
        make_group(
            "Organiser",
            {
                **{f"event.{m}": every for m in ["room", "speaker", "session", "ticketkind"]},
                "event.ticket": "view add change admit",
            },
        )
        make_group("Door", {"event.ticket": "view admit"})
        make_user("admin", "Ada Admin", superuser=True)
        make_user("organiser", "Olga Peric", ["Organiser"], staff=True)
        make_user("door", "Dino Wolf", ["Door"], staff=True)

        rooms = {
            name: Room.objects.create(name=name, position=place)
            for place, name in enumerate(["Hall", "Studio"], 1)
        }
        speakers = {
            name: Speaker.objects.create(name=name, slug=slugify(name), about=about)
            for name, about in SPEAKERS.items()
        }
        today = timezone.localdate()
        for day, clock, minutes, room, kind, title, speaker in PROGRAMME:
            start = datetime.combine(today + timedelta(days=day), time.fromisoformat(clock))
            session = Session.objects.create(
                title=title,
                slug=slugify(title),
                kind=kind,
                room=rooms.get(room),
                start=timezone.make_aware(start),
                minutes=minutes,
                summary="" if kind == "break" else "Bring a question, and leave with another.",
            )
            if speaker:
                session.speakers.add(speakers[speaker])
        for name, about, price, places in [
            ("Day visitor", "One day, whichever you like", 25, 40),
            ("Both days", "Everything, with lunch", 45, 80),
            ("Workshop seat", "Both days, and a seat in the Studio", 70, 3),
        ]:
            TicketKind.objects.create(name=name, about=about, price=price, places=places)
        both, seat = TicketKind.objects.get(name="Both days"), TicketKind.objects.get(places=3)
        for name, kind, status in [
            ("Ana Prieto", both, "paid"),
            ("Ben Carter", both, "reserved"),
            ("Chiara Conti", seat, "paid"),
            ("Efua Mensah", seat, "cancelled"),
        ]:
            email = f"{slugify(name)}@example.com"
            Ticket.objects.create(name=name, email=email, kind=kind, status=status)
        self.stdout.write("Added the programme, and the accounts admin, organiser and door.")
