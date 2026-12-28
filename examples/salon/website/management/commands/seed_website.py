from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from frontroom.seeding import add_page, check_debug, make_user, make_website
from website.models import ContentPage


class Command(BaseCommand):
    help = "Make the website. Run it after the command that fills the data."

    @transaction.atomic
    def handle(self, **options):
        check_debug()
        if ContentPage.objects.exists():
            raise CommandError("There are pages already.")
        home = make_website(
            "Cowlick",
            ContentPage(
                title="Hair grows its own way",
                slug="home",
                intro="Four chairs, no music you have to shout over. Pick a time and it’s yours.",
                seo_title="Hair salon in Porto",
                body=[
                    ("times", {}),
                    ("services", {"heading": "Prices"}),
                    ("stylists", {"heading": "Who cuts"}),
                ],
            ),
        )
        add_page(
            home,
            ContentPage(
                title="Find us",
                slug="find-us",
                intro="The corner with the blue door.",
                show_in_menus=True,
                body=[
                    (
                        "text",
                        "<p>Rua do Remoinho 9, Porto. Two minutes from the tram, and there’s a "
                        "rail outside for bicycles.</p><p>Call 555 0100 while we’re open: Monday "
                        "to Saturday from 9:00 to 17:30, Thursday until 19:30. We close for "
                        "lunch from 12:30 to 13:00.</p>",
                    )
                ],
            ),
        )
        add_page(
            home,
            ContentPage(
                title="Your visits",
                slug="your-visits",
                intro="Look up an appointment, move it or cancel it.",
                show_in_menus=True,
                body=[
                    (
                        "appointment",
                        {
                            "heading": "Your appointment",
                            "help": "Free of charge until three hours before. Your time stays "
                            "yours until you’ve chosen another one.",
                            "layout": "beside",
                        },
                    ),
                    ("appointments", {"heading": "All your appointments"}),
                ],
            ),
        )
        if not User.objects.filter(username="admin").exists():
            make_user("admin", "Ada Admin", superuser=True)
        make_user("writer", "Vera Writer", ["Website writers"])
        self.stdout.write("Made the website, and the account writer. The password is example.")
