import re

from django.contrib.auth.models import Permission
from django.test import TestCase

from frontroom.seeding import make_user

from .models import Room, School, Session, Workshop


class OwnerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana, cls.ben, cls.boss = (
            make_user(name, f"{name} Example", staff=True) for name in ["ana", "ben", "boss"]
        )
        allowed = Permission.objects.filter(content_type__app_label="studios")
        for user in [cls.ana, cls.ben]:
            user.user_permissions.set(allowed.exclude(codename="see_everything"))
        cls.boss.user_permissions.set(allowed)
        cls.north, cls.south = (School.objects.create(name=n) for n in ["North", "South"])
        cls.north.members.add(cls.ana, cls.boss)
        cls.south.members.add(cls.ben)
        cls.kiln = Room.objects.create(name="Kiln", owner=cls.ana)
        cls.attic = Room.objects.create(name="Attic", owner=cls.ben)
        cls.clay = Workshop.objects.create(name="Clay", school=cls.north)
        cls.ink = Workshop.objects.create(name="Ink", school=cls.south)

    def sent(self, sessions=(), **changes):
        rows = {"sessions-TOTAL_FORMS": len(sessions), "sessions-INITIAL_FORMS": 0}
        for number, room in enumerate(sessions):
            rows[f"sessions-{number}-room"] = room.pk
            rows[f"sessions-{number}-day"] = "2027-03-01"
        return {"name": "Changed", "school": self.north.pk, **rows, **changes}

    def names(self, address):
        page = self.client.get(address)
        self.assertEqual(page.status_code, 200)
        return {
            name
            for name in ["Kiln", "Attic", "Clay", "Ink", "North", "South"]
            if re.search(rf">\s*{name}\s*<", page.content.decode())
        }

    def test_lists_and_pages(self):
        lists = {
            "room": {"Kiln", "Attic"},
            "workshop": {"Clay", "Ink"},
            "school": {"North", "South"},
        }
        first = {"room": "Kiln", "workshop": "Clay", "school": "North"}
        pages = {"room": self.attic, "workshop": self.ink, "school": self.south}
        for user, sees_all in [(self.ana, False), (self.boss, True)]:
            self.client.force_login(user)
            for model, names in lists.items():
                with self.subTest(user=user, model=model):
                    address = f"/data/studios/{model}/"
                    self.assertEqual(
                        self.names(address) & names, names if sees_all else {first[model]}
                    )
                    # Another owner's: the page to change it, and the one to delete it.
                    for action in ["change", "delete"]:
                        page = self.client.get(f"{address}{pages[model].pk}/{action}/")
                        self.assertEqual(page.status_code, 200 if sees_all else 302)

    def test_related_choices(self):
        address = f"/data/studios/workshop/{self.clay.pk}/change/"
        self.client.force_login(self.ana)
        self.assertEqual(self.names(address) & {"Attic", "South"}, set())
        self.client.force_login(self.boss)
        self.assertEqual(self.names(address) & {"Attic", "South"}, {"Attic", "South"})

    def test_another_owners_records_are_refused_in_every_kind_of_field(self):
        self.client.force_login(self.ana)
        address = f"/data/studios/workshop/{self.clay.pk}/change/"
        for wrong in [
            self.sent(school=self.south.pk),
            self.sent(rooms=[self.attic.pk]),
            self.sent(sessions=[self.attic]),
        ]:
            with self.subTest(wrong=wrong):
                self.assertNotEqual(self.client.post(address, wrong).status_code, 302)
        self.clay.refresh_from_db()
        self.assertEqual((self.clay.name, self.clay.school), ("Clay", self.north))
        self.assertFalse(self.clay.rooms.exists() or Session.objects.exists())
        good = self.sent(rooms=[self.kiln.pk], sessions=[self.kiln])
        self.assertEqual(self.client.post(address, good).status_code, 302)
        self.assertEqual(Session.objects.get().room, self.kiln)

    def test_a_new_record_belongs_to_whoever_made_it(self):
        self.client.force_login(self.ana)
        sent = {"name": "Cellar", "owner": self.ben.pk}
        self.assertEqual(self.client.post("/data/studios/room/add/", sent).status_code, 302)
        self.assertEqual(Room.objects.get(name="Cellar").owner, self.ana)

    def test_only_privileged_staff_change_the_owner(self):
        sent = {"name": "Kiln", "owner": self.ben.pk}
        for user, owner in [(self.ana, self.ana), (self.boss, self.ben)]:
            self.client.force_login(user)
            address = f"/data/studios/room/{self.kiln.pk}/change/"
            self.assertEqual(self.client.post(address, sent).status_code, 302)
            self.kiln.refresh_from_db()
            self.assertEqual(self.kiln.owner, owner)
