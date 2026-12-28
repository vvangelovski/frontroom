"""
The last seat, asked for at the same moment on the website and by staff, with a connection each. Needs PostgreSQL, since SQLite has one
writer at a time anyway. Runs in ``layouts``, with a database of its own.
"""

import time
from threading import Thread

from django.contrib.messages import get_messages
from django.core.cache import cache
from django.db import connection, transaction
from django.test import Client, TransactionTestCase, skipUnlessDBFeature

from talks.models import Booking, Talk

from .world import address, home, person, seed
from .write import write

EACH = 4


class LastSeat(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_visitors_and_staff_at_once(self):
        seed()
        cache.clear()
        write()
        page = home()
        path, host = address(page)
        block = page.get_data_blocks()[0].id
        talk = Talk.objects.get(title="Ants")
        self.assertEqual((talk.seats, talk.bookings.count()), (1, 0))
        before = Booking.objects.count()
        said = []

        def visit(number, client):
            sent = {"block": block, "talk": talk.pk, "name": f"V{number}", "email": "v@example.com"}
            answer = client.post(path, sent)
            said.append({302: "in", 422: "full"}.get(answer.status_code, answer.status_code))

        def call(number, client):
            sent = {"action": "book_for_a_caller", "_selected_action": [talk.pk]}
            answer = client.post("/django-admin/talks/talk/", sent)
            [message] = map(str, get_messages(answer.wsgi_request))
            said.append("in" if message == "One seat for Ants." else "full")

        def run(ask, number, client):
            try:
                ask(number, client)
            except Exception as error:
                said.append(repr(error))
            finally:
                connection.close()

        threads = []
        for ask in [visit, call]:
            for number in range(EACH):
                client = Client(HTTP_HOST=host)
                if ask is call:
                    client.force_login(person("sam"))
                threads.append(Thread(target=run, args=[ask, number, client]))
        with transaction.atomic():
            # Nobody gets past this until all of them have come this far, so it doesn't depend on luck.
            Talk.objects.select_for_update().get(pk=talk.pk)
            for thread in threads:
                thread.start()
            self.wait_until_all_wait(len(threads))
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(said), ["full"] * (2 * EACH - 1) + ["in"])
        self.assertEqual(talk.bookings.count(), 1)
        self.assertEqual(Booking.objects.count(), before + 1)

    def wait_until_all_wait(self, count):
        for _ in range(200):
            with connection.cursor() as cursor:
                # In a transaction, PostgreSQL shows the connections of the first look again and again.
                cursor.execute("SELECT pg_stat_clear_snapshot()")
                cursor.execute(
                    "SELECT count(*) FROM pg_stat_activity"
                    " WHERE datname = current_database() AND wait_event_type = 'Lock'"
                )
                if cursor.fetchone()[0] == count:
                    return
            time.sleep(0.05)
        self.fail("They don't all wait for the talk.")
