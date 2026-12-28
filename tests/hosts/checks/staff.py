"""Backroom at the address of Django's admin. That the rules are the same is in ``baseline`` and the snapshot."""

from talks.models import Talk

from .world import HIDDEN, HostTests, variant_talk


class Staff(HostTests):
    def test_backroom_draws_it(self):
        self.be("sam")
        page = self.client.get("/django-admin/talks/talk/")
        self.assertContains(page, "/static/backroom/")
        self.assertNotContains(page, "/static/admin/")

    def test_the_link_in_wagtails_menu(self):
        for name, is_there in [("ada", True), ("ed", False)]:
            self.be(name)
            found = '"url": "/django-admin/"' in self.client.get("/admin/").content.decode()
            self.assertEqual(found, is_there, name)

    def test_staff_correct_a_booking(self):
        booking = variant_talk().bookings.first()
        self.be("sam")
        address = f"/django-admin/talks/booking/{booking.pk}/change/"
        self.assertContains(self.client.get(address), booking.name)
        sent = {"talk": booking.talk_id, "name": "Somebody Else", "email": booking.email}
        self.assertEqual(self.client.post(address, sent).status_code, 302)
        booking.refresh_from_db()
        self.assertEqual(booking.name, "Somebody Else")

    def test_staff_may_not_delete(self):
        talk = Talk.objects.filter(title=HIDDEN).first()
        self.be("sam")
        self.assertEqual(
            self.client.get(f"/django-admin/talks/talk/{talk.pk}/delete/").status_code, 403
        )
        sent = {"action": "delete_selected", "_selected_action": [talk.pk], "post": "yes"}
        self.client.post("/django-admin/talks/talk/", sent)
        self.assertTrue(Talk.objects.filter(pk=talk.pk).exists())
