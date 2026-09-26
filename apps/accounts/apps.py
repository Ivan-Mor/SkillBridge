from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "accounts"

    def ready(self):
        # Регистрация extension'а drf-spectacular для кастомного JWT-класса:
        # импорт должен случиться до генерации схемы.
        from accounts import schema  # noqa: F401
