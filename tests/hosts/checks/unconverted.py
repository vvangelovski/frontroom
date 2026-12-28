"""The code is gone, and the blocks are still in the pages."""

from django.db import connection

from home.models import HomePage

from .world import HostTests, beside, edited


class Hidden(HostTests):
    """Wagtail leaves out what it doesn't know, and says nothing."""

    def in_the_table(self):
        """Past Wagtail, which only gives what it knows."""
        with connection.cursor() as cursor:
            cursor.execute("SELECT body FROM home_homepage WHERE page_ptr_id = %s", [self.home.pk])
            return str(cursor.fetchone()[0])

    def test_the_page_is_there_without_it(self):
        page = self.see(self.home)
        self.assertContains(page, "Doors open at seven.")
        self.assertNotContains(page, "Tea &amp; talks")
        self.assertIn("Tea & talks", self.in_the_table())

    def test_the_next_save_loses_it(self):
        """In the page. The versions from before keep it, and "going back" to one loses it again."""
        self.be("ed")
        address = f"/admin/pages/{self.home.pk}/edit/"
        self.assertNotContains(self.client.get(address), "Tea &amp; talks")
        sent = edited(self.home, list(self.home.body), **{"action-publish": "1"})
        self.assertEqual(self.client.post(address, sent).status_code, 302)
        page = HomePage.objects.get(pk=self.home.pk)
        self.assertEqual([c.block_type for c in page.body], ["heading", "text"])
        self.assertNotIn("Tea & talks", self.in_the_table())
        old = [r for r in page.revisions.all() if "Tea & talks" in r.content["body"]]
        self.assertEqual(len(old), 1)
        shown = self.client.get(f"/admin/pages/{page.pk}/revisions/{old[0].pk}/view/")
        self.assertEqual(shown.status_code, 200)
        self.assertNotContains(shown, "Tea &amp; talks")
        reverted = self.client.get(f"/admin/pages/{page.pk}/revisions/{old[0].pk}/revert/")
        self.assertNotContains(reverted, "Tea &amp; talks")


class Kept(HostTests):
    """With ``plain/keep``: a block of the host with the same name in the stream, and the same fields."""

    def test_the_words_are_back(self):
        page = self.see(self.home)
        self.assertContains(page, "<h2>Tea &amp; talks</h2>")
        self.assertContains(page, '<a href="/talks/">Book a talk</a>')
        self.assertNotContains(page, "<select")

    def test_an_older_version_can_be_published(self):
        news = beside("news")
        [old] = [r for r in news.revisions.all() if "Last month" in r.content["body"]]
        self.be("ed")
        start = f"/admin/pages/{news.pk}/"
        for part in ["view", "revert"]:
            page = self.client.get(f"{start}revisions/{old.pk}/{part}/")
            self.assertContains(page, "Last month")
        sent = edited(old.as_object(), **{"action-publish": "1", "revision": old.pk})
        self.assertEqual(self.client.post(f"{start}edit/", sent).status_code, 302)
        self.assertContains(self.see(news), "<h2>Last month</h2>")

    def test_a_draft_can_be_published(self):
        about = beside("about")
        self.be("ed")
        sent = edited(about.get_latest_revision_as_object(), **{"action-publish": "1"})
        self.client.post(f"/admin/pages/{about.pk}/edit/", sent)
        self.assertContains(self.see(about), "<h2>Not published yet</h2>")
