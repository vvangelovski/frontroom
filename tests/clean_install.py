"""
The wheel in an empty environment, and a site made with it. Then the same with a wheel from the
source distribution. Needs ``build`` and a network. Arguments go on to pip, such as "Django~=5.2.0".
"""

import os
import re
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import venv
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/frontroom"
# Nothing of the checkout may help.
CLEAN = {name: value for name, value in os.environ.items() if not name.startswith("PYTHON")}
CLUTTER = re.compile(
    r"\.sqlite3|\.pyc$|\.env$|\.pem$|/(media|\.venv|venv|node_modules|\.tox|\.git)/"
)
SETTINGS = """\
DOMAIN=clean.example.org
SECRET_KEY=only-for-this-test-0123456789-0123456789-0123456789-0123456789
DB_PASSWORD=secret
ADMIN_EMAIL=ada@example.org
"""


def run(*command, folder=ROOT, code=0, **environment):
    command = [str(part) for part in command]
    done = subprocess.run(
        command, cwd=folder, env={**CLEAN, **environment}, capture_output=True, text=True
    )
    if done.returncode != code:
        sys.exit(f"{' '.join(command)}: {done.returncode}\n{done.stdout}\n{done.stderr}")
    return done.stdout + done.stderr


def look_inside(names):
    if clutter := [name for name in names if CLUTTER.search(name)]:
        sys.exit(f"These don't belong in there: {clutter}")
    if sum(name.endswith("LICENSE") for name in names) < 2:
        sys.exit("The license of Frontroom or of Leaflet is missing.")


def install(wheel, place):
    venv.create(place / "env", with_pip=True)
    programs = place / "env" / ("Scripts" if os.name == "nt" else "bin")
    run(programs / "pip", "install", "--quiet", wheel, *sys.argv[1:], folder=place)
    package = run(
        programs / "python", "-c", "import frontroom; print(frontroom.__path__[0])", folder=place
    )
    package = Path(package.strip())
    if not package.is_relative_to(place.resolve()):
        sys.exit(f"That's another one: {package}")
    # What isn't Python has to be in the wheel too: templates, styles, both skills and their files.
    for path in SOURCE.rglob("*"):
        name = path.relative_to(SOURCE)
        if not path.is_file() or "__pycache__" in name.parts:
            continue
        if not (package / name).is_file() or (package / name).read_bytes() != path.read_bytes():
            sys.exit(f"The wheel has no {name}, or another one")
    version = run(programs / "frontroom", "--version", folder=place).strip()
    if f"-{version}-" not in wheel.name:
        sys.exit(f"{wheel.name} says that it's {version}")
    return programs, package


def make_site(programs, place):
    site = place / "site"
    run(programs / "frontroom", "new", site, "--name", "Clean", "--data", "things", folder=place)
    python = programs / "python"
    for command in ["makemigrations", "migrate", "seed_website", "check", "test website"]:
        run(python, "manage.py", *command.split(), folder=site)
    return site


def start(python, site):
    """The way the README says, and a look at the first page and both admins."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    server = subprocess.Popen(
        [python, "manage.py", "runserver", "--noreload", str(port)],
        cwd=site,
        env=CLEAN,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for address in ["/", "/cms/", "/data/", "/static/frontroom/site.css"]:
            for _ in range(150):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}{address}") as answer:
                        answer.read()
                    break
                except urllib.error.HTTPError as error:
                    sys.exit(f"{address} answers {error.code}")
                except urllib.error.URLError:
                    time.sleep(0.2)  # Not up yet.
            else:
                sys.exit("The site doesn't start.")
    finally:
        server.terminate()
        server.wait()


def add_deploy(python, package, site):
    script = package / ".agents/skills/frontroom-deploy/scripts/add_deploy.py"
    run(python, script, site, folder=site)
    run(python, script, site, folder=site)  # Again is fine, as long as nothing was changed.
    mine = site / "deploy/Caddyfile"
    mine.write_text("# Mine\n")
    said = run(python, script, site, folder=site, code=1)
    if "deploy/Caddyfile" not in said or mine.read_text() != "# Mine\n":
        sys.exit(f"It wrote over a file that was changed: {said}")
    run(python, script, site, "--replace", folder=site)
    settings = site.parent / "site.env"
    settings.write_text(SETTINGS)
    server = {"DJANGO_SETTINGS_MODULE": "config.production", "SITE_ENV": str(settings)}
    run(python.parent / "pip", "install", "-q", "-r", site / "deploy/requirements.txt")
    run(python, "manage.py", "check", "--deploy", "--fail-level", "WARNING", folder=site, **server)
    run(
        python,
        "manage.py",
        "collectstatic",
        "--noinput",
        "--dry-run",
        folder=site,
        BUILDING="1",
        DJANGO_SETTINGS_MODULE="config.production",
    )


with tempfile.TemporaryDirectory() as place:
    place = Path(place).resolve()
    run(sys.executable, "-m", "build", "--sdist", "--outdir", place / "sdist", ROOT)
    run(sys.executable, "-m", "build", "--wheel", "--outdir", place / "first", ROOT)
    sdist = next((place / "sdist").glob("*.tar.gz"))
    with tarfile.open(sdist) as archive:
        look_inside(archive.getnames())
        archive.extractall(place / "unpacked", filter="data")
    source = next((place / "unpacked").iterdir())
    run(sys.executable, "-m", "build", "--wheel", "--outdir", place / "second", source)

    [first] = (place / "first").glob("*.whl")
    [second] = (place / "second").glob("*.whl")
    with zipfile.ZipFile(first) as one, zipfile.ZipFile(second) as other:
        look_inside(one.namelist())
        if {i.filename: i.CRC for i in one.infolist()} != {
            i.filename: i.CRC for i in other.infolist()
        }:
            sys.exit("The wheel from the source distribution is another one.")

    programs, package = install(first, place / "a")
    site = make_site(programs, place / "a")
    start(programs / "python", site)
    add_deploy(programs / "python", package, site)
    print(f"{first.name} works by itself.")

    programs, _ = install(second, place / "b")
    make_site(programs, place / "b")
    print(f"So does the one from {sdist.name}.")
