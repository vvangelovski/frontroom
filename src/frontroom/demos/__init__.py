"""
One of the example sites, running on this computer until somebody presses Ctrl+C::

    frontroom demo restaurant

Its database, uploads and log are in a new folder that only this person can read, and that's deleted at
the end. Nothing from the shell reaches the site: a ``PGDATABASE`` or ``DJANGO_SETTINGS_MODULE`` that's
set there belongs to another project.

A site that can be shown this way has a ``demo.py`` with ``SEEDS``, the commands that fill it, and
``introduce(address)``, which says where to look.
"""

import importlib.util
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
# The wheel has them here. In a checkout they're only among the examples.
PLACES = [HERE, HERE.parents[2] / "examples"]
# What each needs besides Frontroom: {module: requirement}. The extra "demo" has the same.
NEEDS = {"restaurant": {"segno": "segno>=1.6,<2"}}
HOST = "127.0.0.1"
FIRST_PORT = 8000
SECONDS_TO_START = 180
# All that the site gets to see of the shell. The rest is what Python and the system need.
PASSED_ON = {
    "PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "TMPDIR", "TEMP", "TMP", "PYTHONUSERBASE",
    "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
    "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH",
}  # fmt: skip


class Trouble(Exception):
    """Why there's no demo, in words for whoever asked for it."""


def find_site(name):
    for place in PLACES:
        if (place / name / "demo.py").is_file():
            return place / name
    raise Trouble(f"This copy of Frontroom has no {name} in it.")


def is_free(port):
    with socket.socket() as probe:
        if os.name != "nt":
            # Otherwise a demo that has just ended still counts. On Windows this means something else.
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((HOST, port))
        except OSError:
            return False
    return True


def choose_port(wanted):
    if wanted:
        if not is_free(wanted):
            raise Trouble(f"Port {wanted} is taken. Leave out --port to get a free one.")
        return wanted
    for port in range(FIRST_PORT, FIRST_PORT + 50):
        if is_free(port):
            return port
    raise Trouble(f"No free port from {FIRST_PORT} on. Name one with --port.")


def start(site, folder, port):
    environment = {name: value for name, value in os.environ.items() if name.upper() in PASSED_ON}
    environment |= {
        "DJANGO_SETTINGS_MODULE": "frontroom.demos.settings",
        "FRONTROOM_DEMO": json.dumps({"site": str(site), "folder": str(folder), "port": port}),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
    }
    # Ctrl+C is for this program, which then ends the other one.
    group = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        if os.name == "nt"
        else {"start_new_session": True}
    )
    with (folder / "server.log").open("wb") as log:
        return subprocess.Popen(
            # With -P, nothing in the folder that it runs in can take the place of a module.
            [sys.executable, "-P", "-m", "frontroom.demos.server"],
            cwd=folder,
            env=environment,
            stdin=subprocess.PIPE,
            stdout=log,
            stderr=subprocess.STDOUT,
            **group,
        )


def stop(server):
    server.stdin.close()  # It ends when it can't read from here any more.
    try:
        server.wait(5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait()


def wait_for(server, folder, address):
    """What the site says about itself, once it answers."""
    # Never by way of a proxy that's set in the shell.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    until = time.monotonic() + SECONDS_TO_START
    while time.monotonic() < until and server.poll() is None:
        # The seeds are done when this is there, and it's never half written.
        if (folder / "introduction.json").exists():
            try:
                with opener.open(address, timeout=30):
                    pass
            except urllib.error.HTTPError as error:
                raise Trouble(f"The first page answers {error.code}.") from None
            except OSError:
                pass  # Not yet.
            else:
                return json.loads((folder / "introduction.json").read_text(encoding="utf-8"))
        time.sleep(0.2)
    log = (folder / "server.log").read_text(encoding="utf-8", errors="replace")
    raise Trouble(
        "The site didn't start. The end of its log:\n\n" + "\n".join(log.splitlines()[-15:])
    )


def end(*_):
    raise KeyboardInterrupt


def run(name, port=None, open_browser=False):
    site = find_site(name)
    needs = NEEDS[name].items()
    if missing := [package for module, package in needs if not importlib.util.find_spec(module)]:
        packages = " ".join(f'"{package}"' for package in missing)
        raise Trouble(
            f"The demo needs what Frontroom alone doesn't. Install it with:\n\n"
            f'    "{sys.executable}" -m pip install {packages}\n'
        )
    port = choose_port(port)
    for signal_name in ["SIGTERM", "SIGHUP"]:  # There's no SIGHUP on Windows.
        if hasattr(signal, signal_name):
            signal.signal(getattr(signal, signal_name), end)

    server = None
    # Only this person can read it, and its name is new each time.
    folder = Path(tempfile.mkdtemp(prefix="frontroom-demo-")).resolve()
    try:
        print(f"Making a {name} in {folder}. This takes half a minute.", flush=True)
        server = start(site, folder, port)
        address = f"http://{HOST}:{port}"
        said = wait_for(server, folder, address)
        print(f"\n{said['text']}\n\nCtrl+C stops it, and deletes {folder}.", flush=True)
        if open_browser:
            webbrowser.open(said["open"])
        server.wait()
        log = (folder / "server.log").read_text(encoding="utf-8", errors="replace")
        raise Trouble("The site stopped:\n\n" + "\n".join(log.splitlines()[-15:]))
    except KeyboardInterrupt:
        print("\nStopping.", flush=True)
    finally:
        # Another Ctrl+C would leave half of it.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        if server:
            stop(server)
        shutil.rmtree(folder, ignore_errors=True)
        if folder.exists():
            print(f"Couldn't delete all of {folder}.", file=sys.stderr)
