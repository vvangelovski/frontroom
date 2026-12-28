import importlib

from django.core.management import call_command


def run(*commands):
    for command in commands:
        importlib.invalidate_caches()  # The step before may have made a migration.
        if command == "seed":
            from .world import seed

            seed()
        else:
            call_command(*command.split(), verbosity=0)
