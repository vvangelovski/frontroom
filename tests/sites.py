"""Makes sites for the tests, and runs their own."""

import os
import re
import subprocess
import sys
from pathlib import Path

import frontroom

SKILL = Path(frontroom.__file__).parent / ".agents/skills/frontroom"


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


def change(path, old, new):
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise AssertionError(f"{path} has {text.count(old)} times {old!r}")
    path.write_text(text.replace(old, new), encoding="utf-8")


def follow_walkthrough(folder):
    """Every file that references/walkthrough.md names, and the changes that it describes."""
    text = (SKILL / "references/walkthrough.md").read_text(encoding="utf-8")
    files = re.findall(r"^`([\w/.]+)`\n\n```\w+\n(.*?)^```$", text, re.M | re.S)
    for name, content in files:
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    change(
        folder / "config/settings.py",
        "BACKROOM = {",
        'BACKROOM = {\n    "HOME": "tools.dashboard.home",',
    )
    change(
        folder / "config/settings.py",
        "# Your models here.",
        '{"title": "Lending", "items": ["tools.Loan", "tools.Tool"]},',
    )
    models = folder / "website/models.py"
    change(models, "class ContentPage", "from .blocks import ToolsBlock\n\n\nclass ContentPage")
    change(
        models, '("picture", ImageBlock()),', '("picture", ImageBlock()), ("tools", ToolsBlock()),'
    )
    urls = folder / "config/urls.py"
    change(
        urls,
        "from django.contrib import admin",
        "from django.contrib import admin\nfrom django.urls import path\nfrom website import views",
    )
    addresses = re.search(r"```\n(path\(.*?)```", text, re.S)[1]
    change(urls, "*site_patterns", f"{addresses}*site_patterns")
    change(
        folder / "website/management/commands/seed_website.py",
        '[("text", "<p>The first part of the first page.</p>")]',
        '[("tools", {"heading": "Find a tool"})]',
    )
    return [name for name, _ in files]
