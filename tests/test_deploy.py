"""The files that the skill ``frontroom-deploy`` adds to a site. Nothing here needs a server."""

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from sites import manage

import frontroom
from frontroom.cli import main

SKILL = Path(frontroom.__file__).parent / ".agents/skills/frontroom-deploy"
SETTINGS = """\
DOMAIN=mends.example.org
SECRET_KEY=a-long-one-with-an-=-in-it-0123456789-0123456789-0123456789
DB_PASSWORD=secret
ADMIN_EMAIL=ada@example.org
EMAIL_HOST=smtp.example.org
EMAIL_PASSWORD=p#a$s'"s=
"""


class DeployTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / "site"
        with contextlib.redirect_stdout(io.StringIO()):
            main(["new", str(self.folder), "--name", "Town Mends", "--data", "places"])

    def add(self, *more):
        command = [sys.executable, SKILL / "scripts/add_deploy.py", self.folder, *more]
        return subprocess.run(command, capture_output=True, text=True)

    def production(self, *command):
        settings = self.folder.parent / "site.env"
        settings.write_text(SETTINGS)
        return manage(
            self.folder,
            *command,
            DJANGO_SETTINGS_MODULE="config.production",
            SITE_ENV=str(settings),
        )

    def test_the_settings_of_a_server(self):
        self.assertEqual(self.add().returncode, 0)
        # No warning either: the few that are left out are named in the settings.
        self.production("check", "--deploy", "--fail-level", "WARNING")
        code = """
from django.conf import settings as s
from django.test import RequestFactory
from config.server import visitor_address
print(s.DEBUG, s.ALLOWED_HOSTS, s.SECRET_KEY[:20], s.EMAIL_HOST_PASSWORD)
request = RequestFactory().get("/", headers={"X-Forwarded-For": "6.6.6.6, 9.9.9.9"})
print(visitor_address(lambda r: r.META["REMOTE_ADDR"])(request))
"""
        found = self.production("shell", "-v0", "-c", code)
        self.assertIn("False ['mends.example.org'] a-long-one-with-an-= p#a$s'\"s=", found)
        # The first one can be made up by whoever asks.
        self.assertIn("\n9.9.9.9", found)

    def test_what_is_changed_there_stays(self):
        self.add()
        mine = self.folder / "deploy/Caddyfile"
        mine.write_text("# Mine\n")
        again = self.add()
        self.assertEqual(again.returncode, 1)
        self.assertIn("deploy/Caddyfile", again.stderr)
        self.assertEqual(mine.read_text(), "# Mine\n")
        self.assertEqual(self.add("--replace").returncode, 0)
        self.assertNotEqual(mine.read_text(), "# Mine\n")

    @unittest.skipIf(os.name == "nt", "They run on Linux")
    def test_the_scripts_can_be_read(self):
        self.add()
        for name in ["site", "push.sh", "first-boot.sh"]:
            with self.subTest(name=name):
                script = self.folder / "deploy" / name
                self.assertTrue(os.access(script, os.X_OK))
                subprocess.run(["bash", "-n", script], check=True)

    @unittest.skipIf(os.name == "nt", "They run on Linux")
    def test_one_release_after_another(self):
        """
        Podman leaves a process running for each container, and that one keeps every file open
        that it was given. The lock on releases can't be one of those.
        """
        self.add()
        programs, home = self.folder.parent / "programs", self.folder.parent / "home"
        programs.mkdir()
        for name, code in {
            "id": "echo 1000",
            "curl": "echo ok",
            "podman": "exit 0",
            "podman-compose": 'case "$*" in *" up "*) sleep 60 >/dev/null 2>&1 & ;; esac',
        }.items():
            (programs / name).write_text(f"#!/bin/bash\n{code}\n")
            (programs / name).chmod(0o755)
        (home / "secrets/web").mkdir(parents=True)
        (home / "secrets/web/site.env").write_text(SETTINGS)
        environment = {
            **os.environ,
            "PATH": f"{programs}:{os.environ['PATH']}",
            "SITE_HOME": str(home),
            "SITE_ENGINE": "podman",
        }
        for name in ["first", "second"]:
            release = home / "releases" / name
            shutil.copytree(self.folder / "deploy", release / "deploy")
            done = subprocess.run(
                ["bash", release / "deploy/site", "release", name],
                env=environment,
                capture_output=True,
                text=True,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual((home / "running").read_text().strip(), name)


if __name__ == "__main__":
    unittest.main()
