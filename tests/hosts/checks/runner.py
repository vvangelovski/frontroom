"""
For ``manage.py test --testrunner checks.runner.SameDatabase``: runs on the database that the site has, with
everything in it. Each test takes back what it did, so the next stage finds what people left there.
"""

import json
import os
from pathlib import Path

from django.test.runner import DiscoverRunner


class SameDatabase(DiscoverRunner):
    def setup_databases(self, **kwargs):
        return []

    def teardown_databases(self, old_config, **kwargs):
        pass

    def run_suite(self, suite, **kwargs):
        result = super().run_suite(suite, **kwargs)
        if name := os.environ.get("SNAPSHOT"):
            from .snapshot import take

            Path(name).write_text(json.dumps(take(), indent=1), encoding="utf-8")
        return result
