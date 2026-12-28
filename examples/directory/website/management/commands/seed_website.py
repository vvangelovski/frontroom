from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from frontroom.seeding import add_page, check_debug, make_user, make_website
from website.models import ContentPage


class Command(BaseCommand):
    help = "Make the website. Run seed_places first."

    @transaction.atomic
    def handle(self, **options):
        check_debug()
        if ContentPage.objects.exists():
            raise CommandError("There are pages already.")
        home = make_website(
            "Skopje Mends",
            ContentPage(
                title="Don’t throw it away yet",
                slug="home",
                intro="People in Skopje who repair things, and where to find them.",
                body=[("places", {"heading": "Find somebody", "show_map": True})],
            ),
        )
        add_page(
            home,
            ContentPage(
                title="Add a place",
                slug="add",
                show_in_menus=True,
                intro="Do you know somebody who mends things? Or is it you?",
                body=[("add_place", {"heading": "Tell us about it"})],
            ),
        )
        make_user("writer", "Vera Writer", ["Website writers"])
        self.stdout.write("Made the website, and the account writer.")
