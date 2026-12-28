from django.core.exceptions import ImproperlyConfigured
from django.test import Client, RequestFactory, TestCase

from courses.models import Course, Enrolment
from frontroom.seeding import make_user, make_website

from .blocks import OwnPlacesBlock
from .models import ContentPage, OwnPage


class PrivateTests(TestCase):
    """docs/self-service.md: a block that shows visitors something of their own."""

    @classmethod
    def setUpTestData(cls):
        home = make_website("Evening Classes", ContentPage(title="Home"))
        cls.block = {"type": "own_places", "value": {"heading": "Your courses"}, "id": "own"}
        cls.page = home.add_child(instance=OwnPage(title="Yours", slug="yours", body=[cls.block]))
        course = Course.objects.create(name="Pottery", slug="pottery", school="north")
        cls.mira, cls.noor = make_user("mira", "Mi Ra"), make_user("noor", "No Or")
        for user in [cls.mira, cls.noor]:
            Enrolment.objects.create(
                course=course, name=user.username, email="same@example.com", account=user
            )
        Enrolment.objects.create(course=course, name="stranger", email="same@example.com")

    def setUp(self):
        self.client = Client(HTTP_HOST="localhost:8000")

    def test_each_sees_their_own(self):
        self.assertContains(self.client.get("/yours/"), "Nothing yet")
        for user, other in [(self.mira, self.noor), (self.noor, self.mira)]:
            self.client.force_login(user)
            page = self.client.get("/yours/")
            self.assertContains(page, f"Pottery, for {user.username}")
            for hidden in [f"for {other.username}", "for stranger", "same@example.com"]:
                self.assertNotContains(page, hidden)

    def test_it_stays_out_of_caches_and_referrers(self):
        for body in [[self.block], [{"type": "list", "value": [{"heading": "In a list"}]}]]:
            self.page.body = body
            self.page.save()
            page = self.client.get("/yours/")
            self.assertIn("private", page["Cache-Control"])
            self.assertIn("no-store", page["Cache-Control"])
            self.assertEqual(page["Referrer-Policy"], "same-origin")

    def test_other_pages_can_be_cached_as_before(self):
        self.page.body = [{"type": "text", "value": "<p>Only text</p>"}]
        self.page.save()
        self.assertNotIn("Cache-Control", self.client.get("/yours/"))

    def test_the_preview_is_an_example(self):
        request = self.page.make_preview_request(preview_mode=self.page.default_preview_mode)
        self.assertContains(request, "Pottery, for A visitor")
        self.assertNotContains(request, "data-live")

    def test_a_page_without_the_mixin(self):
        """It says so at once, and not when a cache gives it to somebody else."""
        request = RequestFactory().get("/")
        request.user = self.mira
        with self.assertRaisesMessage(ImproperlyConfigured, "PrivatePageMixin"):
            OwnPlacesBlock().get_records({}, request)

    def test_a_block_from_elsewhere(self):
        """The page has the mixin, but its own fields have no such block."""
        request = RequestFactory().get("/")
        request.user = self.mira
        self.page.body = []
        self.page.serve(request)
        with self.assertRaises(ImproperlyConfigured):
            OwnPlacesBlock().get_records({}, request)
