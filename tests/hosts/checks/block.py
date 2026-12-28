"""The block on the pages of a host, for visitors and for editors. The same on every host."""

from unittest import mock

from wagtail.models import Page

from home.models import HomePage
from talks.models import Booking, Talk

from .world import GUEST, HIDDEN, HostTests, beside, edited, variant_talk


class Block(HostTests):
    def test_it_shows_what_is_public(self):
        page = self.see(self.home)
        for text in ["Since 1974", "Doors open at seven.", "Tea &amp; talks", variant_talk().title]:
            self.assertContains(page, text)
        for block in self.blocks():
            self.assertContains(page, f'id="block-{block}"', count=1)
        for text in [HIDDEN, GUEST, "quillon"]:
            self.assertNotContains(page, text)

    def test_somebody_books(self):
        block, talk = self.blocks()[0], variant_talk()
        before = talk.bookings.count()
        response = self.send()
        self.assertRedirects(
            response, f"{self.path}?sent={block}#block-{block}", fetch_redirect_response=False
        )
        self.assertContains(self.client.get(response["Location"]), 'role="status"')
        self.assertEqual(talk.bookings.count(), before + 1)

    def test_what_is_wrong_is_said_and_saves_nothing(self):
        wrong = self.assert_saves_nothing(lambda: self.send(email="nonsense", name="Mira M"), 422)
        self.assertContains(wrong, 'value="Mira M"', status_code=422)
        self.assertContains(wrong, 'class="errorlist"', status_code=422)
        self.assertNotContains(wrong, GUEST, status_code=422)

    def test_a_full_talk(self):
        talk = variant_talk()
        Talk.objects.filter(pk=talk.pk).update(seats=talk.bookings.count())
        full = self.assert_saves_nothing(self.send, 422)
        self.assertContains(full, "This talk is full.", status_code=422)

    def test_what_strangers_send_by_hand(self):
        hidden = Talk.objects.filter(title=HIDDEN).first()
        for changes in [{"talk": hidden}, {"talk": 987654}, {"talk": "x"}, {"leave_empty": "x"}]:
            with self.subTest(changes=changes):
                answer = self.assert_saves_nothing(lambda c=changes: self.send(**c), 422)
                self.assertNotContains(answer, HIDDEN, status_code=422)
        # A block that isn't on this page, or only in a draft or an older version of one.
        draft = beside("about").get_latest_revision_as_object().get_data_blocks()[0].id
        self.assert_saves_nothing(lambda: self.send("made-up"), 200)
        self.assert_saves_nothing(lambda: self.send(draft, page=beside("about")), 200)

    def test_a_page_with_a_password_takes_nothing_without_it(self):
        members = beside("members")
        page = self.assert_saves_nothing(lambda: self.send(page=members), 200)
        self.assertNotContains(page, "For members")

    def test_drafts_and_old_versions_are_not_public(self):
        self.assertNotContains(self.see(beside("about")), "Not published yet")
        self.assertNotContains(self.see(beside("news")), "Last month")

    def test_an_editor_previews_changes_and_publishes(self):
        self.be("ed")
        page = HomePage.objects.get(pk=self.home.pk)
        blocks = self.blocks()
        preview = f"/admin/pages/{page.pk}/edit/preview/"
        self.assertTrue(self.client.post(preview, edited(page)).json()["is_valid"])
        shown = self.client.get(preview)
        self.assertContains(shown, "Tea &amp; talks")
        self.assertContains(shown, variant_talk().title)
        self.assertNotContains(shown, HIDDEN)

        sent = edited(page, title="Hello", **{"action-publish": "1"})
        self.assertRedirects(
            self.client.post(f"/admin/pages/{page.pk}/edit/", sent),
            f"/admin/pages/{page.get_parent().pk}/",
            fetch_redirect_response=False,
        )
        self.assertContains(self.see(page), "<h1>Hello</h1>")
        # Saving again keeps the blocks, their ids, and what stands beside them.
        self.assertEqual(self.blocks(), blocks)
        self.assertEqual(
            list(HomePage.objects.get(pk=page.pk).body.raw_data), list(page.body.raw_data)
        )

    def test_an_editor_takes_it_off_and_gets_it_back(self):
        """Ordinary work in Wagtail. A page from before, still open somewhere, can't book any more."""
        self.be("ed")
        block, old = self.blocks()[0], self.home.latest_revision
        bookings = Booking.objects.count()
        others = [one for one in self.home.body if one.block_type in ("heading", "text")]
        start = f"/admin/pages/{self.home.pk}/"
        sent = edited(self.home, others, **{"action-publish": "1"})
        self.assertEqual(self.client.post(f"{start}edit/", sent).status_code, 302)
        page = self.assert_saves_nothing(lambda: self.send(block), 200)
        self.assertNotContains(page, "Tea &amp; talks")
        self.assertEqual(Booking.objects.count(), bookings)

        sent = edited(old.as_object(), **{"action-publish": "1", "revision": old.pk})
        self.assertEqual(self.client.post(f"{start}edit/", sent).status_code, 302)
        self.assertContains(self.see(self.home), "Tea &amp; talks")
        self.assertEqual(self.send(block).status_code, 302)

    def test_closed_for_a_while(self):
        """No form, and none is taken. Everything else on the page stays."""
        with mock.patch("talks.blocks.TalksBlock.get_form", return_value=None):
            page = self.assert_saves_nothing(self.send, 200)
        self.assertContains(page, "Tea &amp; talks")
        self.assertContains(page, variant_talk().title)
        self.assertNotContains(page, 'name="block"')

    def test_a_copy_of_the_page_works_too(self):
        copy = self.home.copy(update_attrs={"slug": "copy", "title": "Copy"}, to=self.home)
        before = Booking.objects.count()
        copy = Page.objects.get(pk=copy.pk).specific
        self.assertEqual(self.send(page=copy).status_code, 302)
        self.assertEqual(Booking.objects.count(), before + 1)
