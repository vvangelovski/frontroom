"""After docs/existing-site.md took it all out: what editors wrote is there, and can be worked with."""

import re
import sys

from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.db import connection

from home.models import HomePage
from talks.models import Booking

from .world import HostTests, beside, edited

STAYS = '<h2>{}</h2><p><a href="/talks/">Book a talk</a></p>'


class Uninstalled(HostTests):
    def test_nothing_of_it_is_left(self):
        for name in ["frontroom", "backroom"]:
            self.assertFalse(apps.is_installed(name))
            self.assertNotIn(name, sys.modules)
        self.assertEqual([t for t in connection.introspection.table_names() if "backroom" in t], [])

    def test_only_two_content_types_of_backroom(self):
        """Without a permission, and with a command of Django they're gone too."""
        left = ContentType.objects.filter(app_label="backroom")
        self.assertLessEqual(left.count(), 2)
        self.assertFalse(left.filter(permission__isnull=False).exists())
        options = {"include_stale_apps": True, "interactive": False, "verbosity": 0}
        call_command("remove_stale_contenttypes", **options)
        self.assertFalse(left.exists())


class Content(HostTests):
    def test_a_booking_through_the_block(self):
        self.assertTrue(Booking.objects.filter(name="Rosamund").exists())

    def test_what_was_published(self):
        page = self.see(self.home)
        self.assert_stays(page, "Tea &amp; talks")
        self.assertContains(page, "Doors open at seven.")

    def test_what_was_only_in_a_draft(self):
        about = beside("about")
        self.assertNotContains(self.see(about), "Not published yet")
        self.publish_latest(about, "Not published yet")

    def assert_stays(self, response, heading):
        """The text that it became. Wagtail's editor adds keys to paragraphs."""
        text = re.sub(' data-block-key="[^"]*"', "", response.content.decode())
        self.assertIn(STAYS.format(heading), text)

    def publish_latest(self, page, heading):
        """Opens what an editor would, and publishes just that."""
        self.be("ed")
        address = f"/admin/pages/{page.pk}/edit/"
        self.assertContains(self.client.get(address), heading)
        draft = page.get_latest_revision_as_object()
        sent = edited(draft, **{"action-publish": "1"})
        self.assertEqual(self.client.post(address, sent).status_code, 302)
        self.assert_stays(self.see(page), heading)

    def test_going_back_to_an_older_version(self):
        news = beside("news")
        old = [r for r in news.revisions.order_by("pk") if "Last month" in r.content["body"]]
        self.assertEqual(len(old), 1)
        self.be("ed")
        start = f"/admin/pages/{news.pk}/revisions/{old[0].pk}/"
        self.assert_stays(self.client.get(f"{start}view/"), "Last month")
        self.assertContains(self.client.get(f"{start}revert/"), "Last month")
        sent = edited(old[0].as_object(), **{"action-publish": "1", "revision": old[0].pk})
        answer = self.client.post(f"/admin/pages/{news.pk}/edit/", sent)
        self.assertEqual(answer.status_code, 302)
        page = self.see(news)
        self.assert_stays(page, "Last month")
        self.assertContains(page, "Read news.")

    def test_no_version_has_the_block(self):
        for page in HomePage.objects.all():
            for version in [page, *(r.as_object() for r in page.revisions.all())]:
                self.assertNotIn("'type': 'talks'", str(list(version.body.raw_data)))
