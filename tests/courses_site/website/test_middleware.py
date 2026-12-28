import logging
import threading
import time
from io import StringIO
from unittest import mock

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import Client, SimpleTestCase, TestCase, override_settings

from courses.models import Course
from frontroom import middleware
from frontroom.middleware import Need, RequestId
from frontroom.seeding import make_website

from .models import ContentPage

HEALTH = ["frontroom.middleware.health", *settings.MIDDLEWARE]


def broken():
    raise OSError("no route to 10.1.2.3, user site, password hunter2")


class HealthTests(SimpleTestCase):
    def needs(self, **asks):
        needs = {name: Need(name, ask) for name, ask in asks.items()}
        own = {"READY_NEEDS": list(asks), "READY_SECONDS": 0.2}
        self.enterContext(mock.patch.object(middleware, "NEEDS", needs))
        self.enterContext(override_settings(MIDDLEWARE=HEALTH, FRONTROOM=own))
        self.client = Client(HTTP_HOST="10.0.0.7")  # What a load balancer asks for.

    def test_all_is_well(self):
        self.needs(database=lambda: None, cache=lambda: None)
        for address in ["/livez", "/readyz", "/healthz"]:
            answer = self.client.get(address)
            self.assertEqual((answer.status_code, answer.content), (200, b"ok"))
            self.assertEqual(answer["Cache-Control"], "no-store")

    def test_one_is_gone(self):
        self.needs(database=lambda: None, cache=broken)
        with self.assertLogs("frontroom.health") as log:
            for _ in range(3):
                answer = self.client.get("/readyz")
                self.assertEqual((answer.status_code, answer.content), (503, b"not ready"))
                self.assertNotRegex(str(answer.headers), "10.1.2.3|cache|OSError")
            self.assertEqual(self.client.get("/livez").content, b"ok")
            middleware.NEEDS["cache"].ask = lambda: None
            self.assertEqual(self.client.get("/readyz").status_code, 200)
        # Once for each change, with the reason for whoever reads the log.
        self.assertEqual(len(log.output), 2)
        self.assertIn("10.1.2.3", log.output[0])
        self.assertIn("answers again", log.output[1])

    def test_one_that_hangs(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        asked = []
        self.needs(database=lambda: asked.append(1) or gate.wait(10))
        before, begun = threading.active_count(), time.monotonic()
        with self.assertLogs("frontroom.health"):
            for _ in range(4):
                self.assertEqual(self.client.get("/readyz").status_code, 503)
        self.assertLess(time.monotonic() - begun, 3)
        self.assertEqual(len(asked), 1)
        self.assertLessEqual(threading.active_count(), before + 1)

    def test_a_need_that_we_do_not_know(self):
        with (
            override_settings(FRONTROOM={"READY_NEEDS": ["databse"]}),
            self.assertRaisesMessage(ImproperlyConfigured, "databse"),
        ):
            middleware.health(None)


class SiteTests(TestCase):
    def test_off_until_somebody_turns_it_on(self):
        make_website("School", ContentPage(title="Home", slug="home"))
        for address in ["/livez", "/readyz", "/healthz"]:
            answer = self.client.get(address, HTTP_HOST="localhost", follow=True)
            self.assertEqual(answer.status_code, 404)
            self.assertNotIn("X-Request-ID", answer)

    def test_one_form_that_breaks(self):
        """The number in the answer finds every line that this request wrote."""
        course = Course.objects.create(name="Etching", slug="etching", places=1, school="art")
        make_website(
            "School", ContentPage(title="Home", slug="home", body=[("courses", {"school": "art"})])
        )
        block = ContentPage.objects.get().body[0].id
        form = {"block": block, "course": course.slug, "name": "Mira", "email": "m@example.com"}

        out = StringIO()
        handler = logging.StreamHandler(out)
        handler.addFilter(RequestId())
        handler.setFormatter(logging.Formatter("[{request_id}] {name}: {message}", style="{"))
        for name in ["django.request", "courses"]:
            logging.getLogger(name).addHandler(handler)
            self.addCleanup(logging.getLogger(name).removeHandler, handler)

        def save(*args):
            logging.getLogger("courses").error("The till doesn't answer")
            raise RuntimeError("Broken")

        on = ["frontroom.middleware.request_id", *settings.MIDDLEWARE]
        with override_settings(MIDDLEWARE=on), mock.patch("website.forms.enrol", side_effect=save):
            client = Client(HTTP_HOST="localhost", raise_request_exception=False)
            answer = client.post("/", form, headers={"X-Request-ID": "made-up\nby me"})
        self.assertEqual(answer.status_code, 500)
        number = answer["X-Request-ID"]
        self.assertRegex(number, r"^[0-9a-f]{16}$")
        lines = [line for line in out.getvalue().splitlines() if line.startswith("[")]
        self.assertEqual(
            lines,
            [
                f"[{number}] courses: The till doesn't answer",
                f"[{number}] django.request: Internal Server Error: /",
            ],
        )
        self.assertNotIn("Broken", answer.content.decode())
        logging.getLogger("courses").error("Later")
        self.assertIn("[-] courses: Later", out.getvalue())
