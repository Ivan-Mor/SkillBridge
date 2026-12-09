"""
Django settings for SkillBridge.

Все настройки окружения (секреты, хосты БД) читаются из переменных окружения
через django-environ. На локальной машине — из файла .env (django-environ
читает его автоматически). В CI/prod — из системных env-переменных.
"""

import sys
from datetime import timedelta
from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# Читаем .env файл, если он есть (локальная разработка). В CI/prod файла нет —
# переменные берутся из системного окружения.
env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

# Делаем каталог apps/ импортируемым, чтобы приложения подключались в
# INSTALLED_APPS как "accounts", а не "apps.accounts".
APPS_DIR = BASE_DIR / "apps"
if str(APPS_DIR) not in sys.path:
    sys.path.insert(0, str(APPS_DIR))


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/

DEBUG = env.bool("DEBUG", default=False)
SECRET_KEY = env.str("SECRET_KEY", default="django-insecure-dev-only-key")
if not DEBUG and SECRET_KEY.startswith("django-insecure"):
    # Известный из репо ключ в проде = подделка подписи JWT/reset-токенов.
    raise ImproperlyConfigured(
        "SECRET_KEY обязателен при DEBUG=False (не оставляйте dev-дефолт)."
    )
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS") or ["localhost", "127.0.0.1"]


# Application definition

INSTALLED_APPS = [
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "accounts",
    "common",
    "matches",
    "profiles",
    "reviews",
    "session_logs",
    "signaling",
    "skills",
    "certificates",
    "channels",
    "rest_framework",
    "drf_spectacular",
    "rest_framework.authtoken",
    "django_filters",
    "corsheaders",
    "storages",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    # Без этих приложений реестр провайдеров allauth пуст (не автодискаверятся).
    "allauth.socialaccount.providers.google",
    "allauth.socialaccount.providers.github",
    "allauth.socialaccount.providers.telegram",
    "dj_rest_auth",
    "notifications.apps.NotificationsConfig",
]

# Кастомная модель пользователя. Менять нельзя после первой миграции.
AUTH_USER_MODEL = "accounts.User"

# django.contrib.sites обязателен для allauth: соц-провайдер привязывается к SITE_ID.
SITE_ID = 1

# ModelBackend — обычный логин по паролю (наш LoginView, админка).
# AuthenticationBackend — allauth: аутентифицирует по SocialAccount (соц-логин).
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.common.middleware.LastSeenMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Обязателен для allauth 65.x: без него manage.py check падает.
    "allauth.account.middleware.AccountMiddleware",
]

REST_FRAMEWORK = {
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
    "DEFAULT_PAGINATION_CLASS": ("rest_framework.pagination.PageNumberPagination"),
    "PAGE_SIZE": 20,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "accounts.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "100/day",
        "user": "1000/day",
        "login": env.str("LOGIN_THROTTLE_RATE", default="5/min"),
        "register": env.str("REGISTER_THROTTLE_RATE", default="5/hour"),
        "password_reset": env.str("PASSWORD_RESET_THROTTLE_RATE", default="5/hour"),
    },
}

CAPTCHA_ENABLED = env.bool("CAPTCHA_ENABLED", default=False)
CAPTCHA_SITE_KEY = env.str("CAPTCHA_SITE_KEY", default="")
CAPTCHA_SECRET_KEY = env.str("CAPTCHA_SECRET_KEY", default="")

if CAPTCHA_ENABLED and not CAPTCHA_SECRET_KEY:
    raise ImproperlyConfigured(
        "CAPTCHA_ENABLED=True требует непустой CAPTCHA_SECRET_KEY"
    )

# OpenAPI-схема и Swagger UI (drf-spectacular).
# SECURITY глобально НЕ задаём: требование jwtAuth добавляется автоматически
# только к вьюхам с JWTAuthentication; глобальный список проставил бы
# замок и публичным эндпоинтам (register и т.п.).

SPECTACULAR_SETTINGS = {
    "TITLE": "SkillBridge API",
    "VERSION": "0.1.0",
    "DESCRIPTION": "API платформы обмена знаниями и навыками SkillBridge.",
    "SERVE_INCLUDE_SCHEMA": False,
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(
        minutes=env.int("ACCESS_TOKEN_LIFETIME_MIN", default=15)
    ),
    "REFRESH_TOKEN_LIFETIME": timedelta(
        days=env.int("REFRESH_TOKEN_LIFETIME_DAYS", default=7)
    ),
    "ROTATE_REFRESH_TOKENS": False,
    "BLACKLIST_AFTER_ROTATION": False,  # свой blacklist в Redis в 1.3.3
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

# USE_JWT: соц-логин dj-rest-auth возвращает наши SimpleJWT, а не legacy
# DRF-токены. Cookies не используем — токены только в теле JSON.
REST_AUTH = {
    "USE_JWT": True,
    "JWT_AUTH_COOKIE": None,
}

# django-allauth. Парольные флоу свои (1.3/1.4), настройки важны только
# для соц-пути: логин по email, username в модели нет.
ACCOUNT_LOGIN_METHODS = {"email"}
# Поле username в модели User нет — allauth должен знать это явно
# (иначе его system check падает с FieldDoesNotExist).
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
# Формы регистрации allauth не используем (регистрация — наш RegisterSerializer);
# соц-юзерам ставим unusable password.
ACCOUNT_SIGNUP_FIELDS = ["email*"]
# Верификация allauth не нужна: у соц-юзеров email подтверждён провайдером,
# у парольных — свой ActivateView (1.4).
ACCOUNT_EMAIL_VERIFICATION = "none"

# QUERY_EMAIL: GitHub не кладёт email в профиль — запрашивается /user/emails,
# где видна отметка verified (важно для линковки аккаунтов).
SOCIALACCOUNT_QUERY_EMAIL = True
SOCIALACCOUNT_EMAIL_REQUIRED = True
# Токены провайдера в БД не храним — нужны только на время логина.
SOCIALACCOUNT_STORE_TOKENS = False
SOCIALACCOUNT_EMAIL_VERIFICATION = "none"

# Линковка соц-аккаунта к существующему юзеру по verified email:
# allauth матчит только e.verified из данных провайдера и подключает
# SocialAccount к найденному юзеру (AUTO_CONNECT).
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True
# Политики линковки/активации/блокировки — accounts.adapters.SocialAccountAdapter.
SOCIALACCOUNT_ADAPTER = "accounts.adapters.SocialAccountAdapter"

TELEGRAM_LOGIN_ENABLED = env.bool(
    "TELEGRAM_LOGIN_ENABLED",
    default=False,
)

TELEGRAM_BOT_TOKEN = env.str(
    "TELEGRAM_BOT_TOKEN",
    default="",
)

TELEGRAM_BOT_ID = env.str(
    "TELEGRAM_BOT_ID",
    default="",
)

if TELEGRAM_LOGIN_ENABLED and not TELEGRAM_BOT_TOKEN:
    raise ImproperlyConfigured(
        "TELEGRAM_LOGIN_ENABLED=True требует непустой TELEGRAM_BOT_TOKEN"
    )

if TELEGRAM_LOGIN_ENABLED and not TELEGRAM_BOT_ID:
    raise ImproperlyConfigured(
        "TELEGRAM_LOGIN_ENABLED=True требует непустой TELEGRAM_BOT_ID"
    )

# Креды из .env (записи SocialApp в БД не нужны). callback_url, прописанный
# в консоли провайдера, должен совпадать с собранным во вьюхах из FRONTEND_URL.
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online"},
        "APP": {
            "client_id": env.str("GOOGLE_OAUTH_CLIENT_ID", default=""),
            "secret": env.str("GOOGLE_OAUTH_CLIENT_SECRET", default=""),
        },
    },
    "github": {
        "SCOPE": ["user:email"],
        "APP": {
            "client_id": env.str("GITHUB_OAUTH_CLIENT_ID", default=""),
            "secret": env.str("GITHUB_OAUTH_CLIENT_SECRET", default=""),
        },
    },
    "telegram": {
        "APP": {
            "client_id": TELEGRAM_BOT_ID,
            "secret": TELEGRAM_BOT_TOKEN,
        },
        "AUTH_PARAMS": {
            "auth_date_validity": 300,
        },
    },
}

# Password reset: срок жизни одноразовой ссылки (в секундах).
PASSWORD_RESET_TIMEOUT = env.int("PASSWORD_RESET_TIMEOUT", default=3600)

# CORS: dev — все origin (фронт на :3000), прод — явный вайтлист.
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
CORS_ALLOW_ALL_ORIGINS = env.bool(
    "CORS_ALLOW_ALL_ORIGINS", default=not CORS_ALLOWED_ORIGINS
)


ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"


# Database
# https://docs.djangoproject.com/en/6.0/ref/settings/#databases

# По умолчанию — sqlite (удобно для юнит-тестов без Postgres). В prod/CI
# переменные POSTGRES_* перекрывают это значение.
DATABASES = {
    "default": env.db_url(
        "DATABASE_URL",
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",  # type: ignore
    )
}

# Если заданы отдельные POSTGRES_* переменные — используем их (приоритет над DATABASE_URL).
if "POSTGRES_HOST" in env:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env.str("POSTGRES_DB"),
            "USER": env.str("POSTGRES_USER"),
            "PASSWORD": env.str("POSTGRES_PASSWORD"),
            "HOST": env.str("POSTGRES_HOST"),
            "PORT": env.str("POSTGRES_PORT", default="5432"),
        }
    }


# Cache
# https://docs.djangoproject.com/en/6.0/topics/cache/

# Redis-пароль (опционально): пустой — без аутентификации (dev за 127.0.0.1).
_REDIS_PASSWORD = env.str("REDIS_PASSWORD", default="")
_REDIS_AUTH = f":{_REDIS_PASSWORD}@" if _REDIS_PASSWORD else ""

if "REDIS_HOST" in env:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": (
                f"redis://{_REDIS_AUTH}"
                f"{env.str('REDIS_HOST')}:{env.str('REDIS_PORT', default='6379')}/0"
            ),
        }
    }


# Password validation
# https://docs.djangoproject.com/en/6.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.0/topics/i18n/

LANGUAGE_CODE = "en-us"

TIME_ZONE = "UTC"

USE_I18N = True

USE_TZ = True


# Celery
# https://docs.celeryq.dev/en/stable/userguide/configuration.html
# Broker — Redis DB 1 (кэш на DB 0, result backend на DB 2; один контейнер redis).
_REDIS_URL = (
    f"redis://{_REDIS_AUTH}"
    f"{env.str('REDIS_HOST', default='localhost')}:{env.str('REDIS_PORT', default='6379')}"
)
CELERY_BROKER_URL = env.str("CELERY_BROKER_URL", default=f"{_REDIS_URL}/1")
CELERY_RESULT_BACKEND = env.str("CELERY_RESULT_BACKEND", default=f"{_REDIS_URL}/2")
CELERY_TIMEZONE = TIME_ZONE
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
# Eager-режим: таски выполняются синхронно в том же процессе (для тестов).
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=False)

# Channel layer — Redis DB 3 (кэш 0, Celery 1/2). Без REDIS_HOST — InMemory
# (pytest без Redis). Не использовать URL без номера БД: DB 0 занята кэшем
# (в т.ч. jwt:blacklist:*).
if "REDIS_HOST" in env:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {
                "hosts": [f"{_REDIS_URL}/3"],
            },
        }
    }
else:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.0/howto/static-files/

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

STORAGES = {
    "default": {
        "BACKEND": env.str(
            "DJANGO_DEFAULT_STORAGE_BACKEND",
            default="django.core.files.storage.FileSystemStorage",
        ),
        "OPTIONS": {},
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}
# Отдельный атрибут (не только ветка if): certificates.storages выбирает
# хранилище сертификатов по settings.USE_S3.
USE_S3 = env.bool("USE_S3", default=False)
if USE_S3:
    # Именно AWS_S3_ENDPOINT_URL читает django-storages; AWS_ENDPOINT_URL
    # раньше работал случайно — его подхватывал boto3 из os.environ.
    # http://minio:9000 (dev) | https://storage.yandexcloud.net (prod)
    AWS_S3_ENDPOINT_URL = env.str(
        "AWS_S3_ENDPOINT_URL",
        default=env.str("AWS_ENDPOINT_URL", default=""),
    )
    AWS_ACCESS_KEY_ID = env.str("AWS_ACCESS_KEY_ID")
    AWS_SECRET_ACCESS_KEY = env.str("AWS_SECRET_ACCESS_KEY")
    AWS_STORAGE_BUCKET_NAME = env.str("AWS_STORAGE_BUCKET_NAME", default="skillbridge")
    AWS_S3_REGION_NAME = env.str("AWS_S3_REGION_NAME", default="ru-central1")
    AWS_S3_FILE_OVERWRITE = False
    AWS_QUERYSTRING_AUTH = False  # публичные URL без подписи
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {},
    }


# Email: MAILERS (Django 6.x); EMAIL_*-настройки удалены в 7.0.
# https://docs.djangoproject.com/en/6.0/topics/email/
# Dev: SMTP на Mailpit (mailpit:1025 в docker, localhost:1025 локально).
# Если EMAIL_HOST не задан — fallback на console backend (письма в stdout).
if "EMAIL_HOST" in env:
    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": env.str("EMAIL_HOST"),
                "port": env.int("EMAIL_PORT", default=1025),
                "username": env.str("EMAIL_HOST_USER", default=""),
                "password": env.str("EMAIL_HOST_PASSWORD", default=""),
                "use_tls": env.bool("EMAIL_USE_TLS", default=False),
                "use_ssl": env.bool("EMAIL_USE_SSL", default=False),
            },
        },
    }
else:
    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.console.EmailBackend",
        },
    }

DEFAULT_FROM_EMAIL = env.str(
    "DEFAULT_FROM_EMAIL", default="SkillBridge <noreply@localhost>"
)
# URL фронта для ссылок в письмах
FRONTEND_URL = env.str("FRONTEND_URL", default="http://localhost:3000").rstrip("/")
