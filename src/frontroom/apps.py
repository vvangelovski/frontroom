from django.apps import AppConfig


class FrontroomConfig(AppConfig):
    name = "frontroom"

    def ready(self):
        from . import checks  # noqa: F401
