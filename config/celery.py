import os

from celery import Celery

# DJANGO_SETTINGS_MODULE нужен, чтобы Celery загрузил настройки Django
# (INSTALLED_APPS, REDIS_HOST и т.д.) до autodiscover.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("skillbridge")

# Настройки читаются из django.conf:settings. Параметр namespace="CELERY"
# означает, что Celery смотрит на ключи с префиксом CELERY_:
#   CELERY_BROKER_URL  -> app.conf.broker_url
#   CELERY_TIMEZONE    -> app.conf.timezone
# Это позволяет держать конфиг Celery рядом с остальными settings.
app.config_from_object("django.conf:settings", namespace="CELERY")

# autodiscover_tasks() ищет модуль tasks.py в каждом приложении из
# INSTALLED_APPS и регистрирует его @shared_task/@app.task.
app.autodiscover_tasks()
