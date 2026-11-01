"""Хранилище сертификатов: приватные объекты с подписанными URL.

Сертификаты — персональные документы: публичный анонимный доступ в бакете
для них закрыт, URL подписываются и живут ограниченное время. Аватары
остаются на дефолтном публичном хранилище (AWS_QUERYSTRING_AUTH=False).
"""

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from storages.backends.s3 import S3Storage


class PrivateS3Storage(S3Storage):
    # Атрибут класса перекрывает Django-настройку AWS_QUERYSTRING_AUTH=False
    # (BaseStorage применяет дефолты только к отсутствующим атрибутам).
    querystring_auth = True
    querystring_expire = 3600  # подпись ссылки живёт час


def private_media_storage():
    """Storage поля Certificate.file: S3 с подписью; без USE_S3 — файловая
    система (локальная разработка и тесты)."""
    if getattr(settings, "USE_S3", False):
        return PrivateS3Storage()
    return FileSystemStorage()
