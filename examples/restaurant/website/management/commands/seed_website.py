from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from frontroom.seeding import add_page, check_debug, make_user, make_website
from website.models import ContentPage, HomePage


class Command(BaseCommand):
    help = "Make the website. Run it after the command that fills the data."

    @transaction.atomic
    def handle(self, **options):
        check_debug()
        if HomePage.objects.exists():
            raise CommandError("There are pages already.")
        home = make_website(
            "Long Pepper",
            HomePage(
                title="Long Pepper",
                slug="home",
                intro="Grilled meat, beans from the clay pot, and peppers with everything. The same menu wherever we are.",
                body=[
                    ("branches", {"heading": "Where we are"}),
                    ("favourites", {"heading": "What people come back for"}),
                ],
            ),
        )
        add_page(
            home,
            ContentPage(
                title="How it works",
                slug="how-it-works",
                show_in_menus=True,
                intro="Order from your table, or order ahead and pick it up.",
                body=[
                    (
                        "text",
                        "<h2>At a table</h2><p>Sit down and wave. We open your table, and then the code "
                        "on it takes your orders. Order as often as you like. The same page calls a "
                        "waiter and asks for the bill.</p>"
                        "<h2>To pick up</h2><p>Choose the restaurant above, then your dishes and a time. "
                        "The page after that shows when it’s ready.</p>"
                        "<h2>Paying</h2><p>At the counter, when you leave or when you collect.</p>"
                        "<h2>Allergies</h2><p>The menu says what each dish contains. Our kitchens are "
                        "small, so please tell us too.</p>",
                    ),
                    ("orders", {"heading": "What you ordered"}),
                ],
            ),
        )
        if not User.objects.filter(username="admin").exists():
            make_user("admin", "Ada Admin", superuser=True)
        make_user("writer", "Vera Writer", ["Website writers"])
        self.stdout.write("Made the website, and the account writer. The password is example.")
