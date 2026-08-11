from django.apps import AppConfig


class MatchesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "matches"

    def ready(self):
        # Импорт signals подключает @receiver'ы при старте Django (надёжно
        # для request-flow, tests, management commands).
        from . import signals  # noqa: F401
