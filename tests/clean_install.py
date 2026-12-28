"""
The wheel in an empty environment, and a site made with it. Then the same with a wheel from the
source distribution, and "frontroom demo" with both. Needs ``build`` and a network. Arguments go on to pip, such as "Django~=5.2.0".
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
from concurrent.futures import ThreadPoolExecutor
from email import message_from_bytes
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.parse import urlencode, urljoin

from demo import Demo

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/frontroom"
RESTAURANT = ROOT / "examples/restaurant"
# For people who work on it, and what a run in the checkout leaves.
NOT_IN_THE_DEMO = {"README.md", "SPEC.md", "manage.py", "db.sqlite3", "media", "staticfiles"}
# Nothing of the checkout may help.
CLEAN = {name: value for name, value in os.environ.items() if not name.startswith("PYTHON")}
CLUTTER = re.compile(
    r"\.sqlite3|\.pyc$|\.env$|\.pem$|/(media|\.venv|venv|node_modules|\.tox|\.git)/"
)
# When something new from others comes along, name its license in pyproject.toml and the README too.
LICENSES = "MIT AND BSD-2-Clause AND 0BSD AND OFL-1.1"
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


def look_at_licenses(wheel):
    """Each license that comes along is named, and pip finds its text."""
    [metadata] = [name for name in wheel.namelist() if name.endswith(".dist-info/METADATA")]
    told = message_from_bytes(wheel.read(metadata))
    if told["License-Expression"] != LICENSES:
        sys.exit(f"The wheel says that it's under {told['License-Expression']}")
    place = metadata.replace("METADATA", "licenses/")
    texts = {wheel.read(place + name) for name in told.get_all("License-File")}
    for name in wheel.namelist():
        if name.endswith(("LICENSE", ".OFL.txt")) and wheel.read(name) not in texts:
            sys.exit(f"{name} isn't in license-files")
    if len(texts) != 6:
        sys.exit(f"Another number of licenses: {told.get_all('License-File')}")


def compare(source, target, leave_out=()):
    """What isn't Python has to be in the wheel too: templates, styles, both skills and their files."""
    for path in source.rglob("*"):
        name = path.relative_to(source)
        if not path.is_file() or "__pycache__" in name.parts or name.parts[0] in leave_out:
            continue
        if not (target / name).is_file() or (target / name).read_bytes() != path.read_bytes():
            sys.exit(f"The wheel has no {name}, or another one")


def install(wheel, place):
    venv.create(place / "env", with_pip=True)
    begun = time.monotonic()
    programs = place / "env" / ("Scripts" if os.name == "nt" else "bin")
    run(programs / "pip", "install", "--quiet", wheel, *sys.argv[1:], folder=place)
    print(f"Installed in {time.monotonic() - begun:.0f} s.")
    package = run(
        programs / "python", "-c", "import frontroom; print(frontroom.__path__[0])", folder=place
    )
    package = Path(package.strip())
    if not package.is_relative_to(place.resolve()):
        sys.exit(f"That's another one: {package}")
    compare(SOURCE, package)
    compare(RESTAURANT, package / "demos/restaurant", NOT_IN_THE_DEMO)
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
    port = free_port()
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


def free_port():
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        return free.getsockname()[1]


def try_demo(programs, place):
    """First without what it needs besides Frontroom, then with the command that it prints."""
    command = [programs / "frontroom", "demo", "restaurant", "--port", str(free_port())]
    said = run(*command, folder=place, code=1)
    needed = re.search(r'^ +"(.+)" -m pip install "(.+)"$', said, re.M)
    if not needed or Path(needed[1]).parent != programs:
        sys.exit(f"It doesn't say what's missing: {said}")
    run(needed[1], "-m", "pip", "install", "--quiet", needed[2], folder=place)

    begun = time.monotonic()
    demo = Demo(*command, folder=place, env=CLEAN)
    try:
        demo.wait_until_open()
        print(f"The demo opened in {time.monotonic() - begun:.0f} s.")
        look_at_demo(demo)
    finally:
        code = demo.stop()
    if code or Path(demo.folder).exists():
        sys.exit(f"The demo left something behind, or ended with {code}:\n{demo.said}")


def look_at_demo(demo):
    """Both windows, with what's from the seeds, and every file that they load."""
    browser = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(CookieJar())
    )

    def get(address, data=None):
        with browser.open(address, data, timeout=30) as answer:
            return answer.read().decode("utf-8", errors="replace")

    guest, login = get(demo.guest), get(demo.kitchen)
    token = re.search(r'name="csrfmiddlewaretoken" value="(\w+)"', login)[1]
    form = {"username": "mill-manager", "password": "example", "csrfmiddlewaretoken": token}
    form["next"] = demo.kitchen.removeprefix(demo.address)
    kitchen = get(f"{demo.address}/cms/login/", urlencode(form).encode())
    for page, text in [(guest, "Shopska"), (kitchen, "What we’re out of"), (kitchen, "Ten kebapi")]:
        if text not in page:
            sys.exit(f"A page of the demo has no {text!r}:\n{page}")
    files = set(re.findall(r'(?:href|src)="(/static/[^"]+)"', guest + kitchen))
    if len(files) < 5:
        sys.exit(f"The pages load only {files}")
    for file in files:
        text = get(demo.address + file)
        if file.endswith(".css"):
            for inside in re.findall(r"url\(['\"]?([^'\")]+)", text):
                if not inside.startswith("data:"):
                    get(urljoin(demo.address + file, inside))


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
        look_at_licenses(one)
        if {i.filename: i.CRC for i in one.infolist()} != {
            i.filename: i.CRC for i in other.infolist()
        }:
            sys.exit("The wheel from the source distribution is another one.")

    def try_first():
        programs, package = install(first, place / "a")
        try_demo(programs, place / "a")
        site = make_site(programs, place / "a")
        start(programs / "python", site)
        add_deploy(programs / "python", package, site)
        print(f"{first.name} works by itself.")

    def try_second():
        programs, _ = install(second, place / "b")
        try_demo(programs, place / "b")
        make_site(programs, place / "b")
        print(f"So does the one from {sdist.name}.")

    with ThreadPoolExecutor() as both:
        for part in [both.submit(try_first), both.submit(try_second)]:
            part.result()
