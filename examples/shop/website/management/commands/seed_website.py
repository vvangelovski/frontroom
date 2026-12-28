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
            "Mild Panic",
            ContentPage(
                title="Hot sauce until it’s gone",
                slug="home",
                intro="We make about a hundred bottles at a time. When they’re sold, we make something else.",
                seo_title="Hot sauce in small batches",
                body=[("shelf", {}), ("next", {"heading": "What we make next"})],
            ),
        )
        add_page(
            home,
            ContentPage(
                title="How it’s made",
                slug="how-its-made",
                intro="One kitchen, one big pot, two people and an extractor fan that has seen things.",
                show_in_menus=True,
                body=[
                    (
                        "text",
                        "<h2>One pot is one batch</h2><p>Our pot holds enough for about a hundred bottles. Each "
                        "batch has a number, and it’s on the label. If something is ever wrong with one, we "
                        "know who has it.</p><h2>Nothing in it that you can’t say aloud</h2><p>Vegetables, "
                        "chillies, vinegar and salt, and sometimes fruit. Everything is on the page of each "
                        "sauce, with the allergens in bold.</p><h2>Ordering in advance</h2><p>For some batches "
                        "you can pay before they exist. It helps us buy the chillies. Until the day it’s "
                        "bottled you can change your mind and get your money back.</p>",
                    )
                ],
            ),
        )
        add_page(
            home,
            ContentPage(
                title="Shipping",
                slug="shipping",
                intro="Within the EU, in boxes that survive being dropped. We’ve tried.",
                show_in_menus=True,
                body=[
                    ("shipping", {"heading": "What it costs"}),
                    (
                        "text",
                        "<h2>Or collect it</h2><p>Fermentation Lane 9 in Maribor. Choose “I’ll collect it” in the "
                        "basket, and wait for our email that it’s ready.</p>",
                    ),
                ],
            ),
        )
        if not User.objects.filter(username="admin").exists():
            make_user("admin", "Ada Admin", superuser=True)
        make_user("writer", "Vera Writer", ["Website writers"])
        self.stdout.write("Made the website, and the account writer. The password is example.")
