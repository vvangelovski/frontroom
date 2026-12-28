"""The wheel in an empty environment, and a site made with it. Needs ``build`` and a network."""

import os
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*command, folder=ROOT):
    subprocess.run([str(part) for part in command], cwd=folder, check=True)


with tempfile.TemporaryDirectory() as place:
    place = Path(place)
    run(sys.executable, "-m", "build", "--outdir", place / "dist", ROOT)
    venv.create(place / "env", with_pip=True)
    programs = place / "env" / ("Scripts" if os.name == "nt" else "bin")
    wheel = next((place / "dist").glob("*.whl"))
    run(programs / "pip", "install", "--quiet", wheel, *sys.argv[1:])
    site = place / "site"
    run(programs / "frontroom", "new", site, "--name", "Clean", "--data", "things")
    python = programs / "python"
    for command in ["makemigrations", "migrate", "seed_website", "check", "test website"]:
        run(python, "manage.py", *command.split(), folder=site)
    # What isn't Python has to be in the wheel too.
    package = next((place / "env").rglob("site-packages/frontroom"))
    for name in [
        ".agents/skills/frontroom/SKILL.md",
        ".agents/skills/frontroom/scripts/check_browser.py",
        ".agents/skills/frontroom-deploy/SKILL.md",
        ".agents/skills/frontroom-deploy/assets/deploy/site",
        "site_template/.gitignore",
        "static/frontroom/vendor/leaflet/leaflet.js",
    ]:
        if not (package / name).is_file():
            sys.exit(f"The wheel has no {name}")
print("The wheel works by itself.")
