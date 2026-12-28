from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from frontroom.seeding import add_page, check_debug, make_user, make_website
from website.models import ContentPage


class Command(BaseCommand):
    help = "Make the website. Run seed_rentals first."

    @transaction.atomic
    def handle(self, **options):
        check_debug()
        if ContentPage.objects.exists():
            raise CommandError("There are pages already.")
        home = make_website(
            "Sandhaven Stays",
            ContentPage(
                title="Wake up by the harbour",
                slug="home",
                intro="Six homes in Sandhaven, all a short walk from the beach.",
                body=[("homes", {"heading": "Find a home"})],
            ),
        )
        add_page(
            home,
            ContentPage(
                title="Good to know",
                slug="good-to-know",
                show_in_menus=True,
                intro="Keys, bins and the ferry.",
                body=[
                    (
                        "text",
                        "<p>The key is in a box by the door. We send the code the day before.</p>",
                    )
                ],
            ),
        )
        # The example's own accounts have no name or address, and Wagtail's page "Account" asks.
        for user in User.objects.filter(email=""):
            user.first_name, user.last_name = user.username.title(), "Example"
            user.email = f"{user.username}@example.com"
            user.save()
        make_user("writer", "Vera Writer", ["Website writers"])
        self.stdout.write("Made the website, and the account writer.")
