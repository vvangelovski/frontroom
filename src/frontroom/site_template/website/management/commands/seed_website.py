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
            "__NAME__",
            ContentPage(
                title="__NAME__",
                slug="home",
                intro="Say here what people can do on this site.",
                body=[("text", "<p>The first part of the first page.</p>")],
            ),
        )
        add_page(
            home,
            ContentPage(
                title="About",
                slug="about",
                show_in_menus=True,
                body=[("text", "<p>Who is behind this, and how to reach them.</p>")],
            ),
        )
        if not User.objects.filter(username="admin").exists():
            make_user("admin", "Ada Admin", superuser=True)
        make_user("writer", "Vera Writer", ["Website writers"])
        self.stdout.write("Made the website, and the account writer. The password is example.")
