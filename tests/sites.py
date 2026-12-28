"""Makes sites for the tests, and runs their own."""

import os
import subprocess
import sys


def run(folder, *command, **environment):
    done = subprocess.run(
        [sys.executable, *command],
        cwd=folder,
        capture_output=True,
        text=True,
        env={**os.environ, **environment},
    )
    if done.returncode:
        raise AssertionError(f"{' '.join(command)}\n{done.stdout}\n{done.stderr}")
    return done.stdout


def manage(folder, *command, **environment):
    return run(folder, "manage.py", *command, **environment)
