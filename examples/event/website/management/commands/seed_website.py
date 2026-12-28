from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from frontroom.seeding import add_page, check_debug, make_user, make_website
from website.models import ContentPage


class Command(BaseCommand):
    help = "Make the website. Run seed_event first."

    @transaction.atomic
    def handle(self, **options):
        check_debug()
        if ContentPage.objects.exists():
            raise CommandError("There are pages already.")
        home = make_website(
            "Small Web Days",
            ContentPage(
                title="Two days about websites that last",
                slug="home",
                intro="Talks in the Hall, workshops in the Studio, and long lunches.",
                body=[
                    ("timetable", {"heading": "Timetable"}),
                    ("speakers", {"heading": "Who’s there"}),
                ],
            ),
        )
        add_page(
            home,
            ContentPage(
                title="Tickets",
                slug="tickets",
                show_in_menus=True,
                intro="Reserve here, and pay at the door.",
                body=[("tickets", {"heading": "What there is"})],
            ),
        )
        make_user("writer", "Vera Writer", ["Website writers"])
        self.stdout.write("Made the website, and the account writer.")
