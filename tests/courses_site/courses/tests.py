from threading import Barrier, Thread

from django.db import connection
from django.test import TransactionTestCase, skipUnlessDBFeature

from .models import Course
from .services import CourseFull, enrol


class LastPlaceTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_many_at_once(self):
        """Only with PGDATABASE: SQLite has one writer at a time anyway."""
        for round_number in range(10):
            course = Course.objects.create(name="Drawing", slug=f"d{round_number}", places=1)
            found, start = [], Barrier(8)

            def ask(number, course=course, found=found, start=start):
                start.wait()
                try:
                    enrol(course, f"Person {number}", "p@example.com")
                    found.append("in")
                except CourseFull:
                    found.append("full")
                except Exception as error:
                    found.append(repr(error))
                finally:
                    connection.close()

            threads = [Thread(target=ask, args=[number]) for number in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(sorted(found), ["full"] * 7 + ["in"])
            self.assertEqual(course.enrolments.count(), 1)
