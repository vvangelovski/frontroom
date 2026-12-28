"""Starts ``frontroom demo`` the way a person does, and reads what it prints. Needs only Python."""

import contextlib
import re
import signal
import subprocess
import threading


class Demo:
    def __init__(self, *command, folder, **options):
        self.program = subprocess.Popen(
            command,
            cwd=folder,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            **options,
        )
        self.said = ""

    def wait_until_open(self, seconds=200):
        """Reads up to the last line, which comes when the site answers."""
        impatient = threading.Timer(seconds, self.program.kill)
        impatient.start()
        try:
            for line in self.program.stdout:
                self.said += line
                if line.startswith("Ctrl+C"):
                    break
            else:
                raise AssertionError(f"The demo didn't open:\n{self.said}")
        finally:
            impatient.cancel()
        self.folder = re.search(r"in (\S*frontroom-demo-\S+)\. ", self.said)[1]
        self.kitchen = re.search(r"Kitchen +(\S+)", self.said)[1]
        self.guest = re.search(r"Guest +(\S+)", self.said)[1]
        self.address = re.search(r"Website +(\S+)/", self.said)[1]
        return self

    def stop(self, how=signal.SIGINT):
        with contextlib.suppress(ProcessLookupError):
            self.program.send_signal(how)
        self.said += self.program.communicate(timeout=20)[0]
        return self.program.returncode
