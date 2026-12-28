"""For postgres.py: says which database the tests had, and refuses any other than PostgreSQL."""

import json
import os
from pathlib import Path

from django.db import connection
from django.test.runner import DiscoverRunner


class PostgresRunner(DiscoverRunner):
    def setup_databases(self, **kwargs):
        # Before it makes one, so that nothing happens to a database that isn't meant.
        if connection.vendor != "postgresql":
            raise SystemExit(f"These tests are for PostgreSQL, and this is {connection.vendor}.")
        return super().setup_databases(**kwargs)

    def run_suite(self, suite, **kwargs):
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_setting('server_version'), current_database()")
            version, name = cursor.fetchone()
        found = f"{connection.vendor} {version}, database {name}"
        print(f"The tests run on {found}", flush=True)
        result = super().run_suite(suite, **kwargs)
        report = {
            "database": found,
            "tests": result.testsRun,
            "skipped": [[str(test), reason] for test, reason in result.skipped],
        }
        Path(os.environ["TEST_REPORT"]).write_text(json.dumps(report))
        return result
