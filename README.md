<div align="center">

# 🚀 SkillBridge

### Learn. Teach. Grow Together.

Современная веб-платформа для обмена знаниями и навыками между людьми.

![Python](https://img.shields.io/badge/Python-3.13-blue)
![Django](https://img.shields.io/badge/Django-6.x-success)
![DRF](https://img.shields.io/badge/DRF-3.x-red)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-blue)
![Redis](https://img.shields.io/badge/Redis-7-red)
![License](https://img.shields.io/badge/License-MIT-green)

</div>

---

# 📖 О проекте

**SkillBridge** — это веб-платформа, позволяющая пользователям обмениваться знаниями и навыками без денежного взаимодействия.

Основная идея проекта заключается в том, что каждый человек обладает знаниями, которыми может поделиться, и одновременно хочет освоить новые навыки.

Пример:

> 👨 Алексей умеет Django и хочет изучить Blender.

> 👩 Мария отлично владеет Blender и хочет научиться Python.

SkillBridge помогает таким пользователям найти друг друга и организовать взаимное обучение: алгоритм мэтчинга считает взаимные навыки, друзья получают приоритет, а дальше пользователи сами договариваются о формате.

---

# ✨ Основные возможности

- 🔐 регистрация с капчей и активацией по email, JWT-аутентификация (access/refresh, logout через blacklist в Redis);
- 🔑 OAuth-логин через Google и GitHub (линковка аккаунтов по verified email);
- 👤 персональный профиль с аватаром (S3/MinIO);
- 🧠 каталог навыков с категориями (M2M-модель вместо enum);
- 📝 заявки на новые навыки с очередью модерации (approve/reject только из PENDING);
- 🤝 друзья: заявки с accept/decline/cancel, списки входящих/исходящих, онлайн-статус;
- 🎯 мэтчинг по взаимным навыкам с бустом для друзей (`FRIEND_BOOST`) и кэшем Redis;
- ⭐ отзывы и рейтинг пользователей;
- 📜 сертификаты, журнал онлайн-сессий;
- ⚡ WebSocket-сигналинг (Django Channels, Redis channel layer);
- 📚 OpenAPI-схема + Swagger UI / ReDoc (drf-spectacular);
- 🛡 административная панель.

В разработке: Telegram-логин, уведомления, избранное.

---

# 🛠 Используемый стек

## Backend

- Python 3.13
- Django 6.x + Django REST Framework
- SimpleJWT, django-allauth (Google/GitHub OAuth)
- Celery (письма), Django Channels + Daphne (WebSocket)
- PostgreSQL 16, Redis 7, MinIO (S3)

## Инфраструктура и инструменты

- Docker Compose: `db` / `redis` / `minio` / `mailpit` / `web` (daphne:8000)
- uv (менеджер зависимостей), Ruff (lint + format), pre-commit
- GitHub Actions: ruff → makemigrations --check → pytest → docker-build

---

# 🏛 Архитектура

Проект разрабатывается согласно принципам:

- MTV (Django)
- Service Layer
- Thin Views
- DRY
- KISS / YAGNI

Бизнес-логика выносится в сервисный слой и селекторы, а представления отвечают только за обработку HTTP-запросов.

---

# 🔌 REST API

Базовый префикс — `/api/`. Аутентификация — JWT (Bearer). Списки пагинированы: `{count, next, previous, results}`, 20 на страницу.

Интерактивная документация: **Swagger UI** — `/api/schema/swagger-ui/`, ReDoc — `/api/schema/redoc/`, схема — `/api/schema/`.

## Auth — `/api/auth/`

| Метод и путь | Описание |
|---|---|
| `POST /register/` | регистрация с капчей → неактивный аккаунт + письмо с активацией |
| `POST /activate/` | активация по `{uid, token}` |
| `POST /login/` | JWT-пара (заблокированным — 403; scoped throttle) |
| `POST /refresh/` | обновление access (проверка blacklist) |
| `POST /verify/` | проверка токена |
| `POST /logout/` | access (+опц. refresh) в blacklist |
| `GET /me/` | текущий юзер: `profile` + `skills` (с `skill_categories`) |
| `POST /password/change/` | смена пароля |
| `POST /password/reset/` | запрос сброса (письмо, если email существует) |
| `POST /password/reset/confirm/` | сброс по `{uid, token, new_password}` |
| `POST /google/`, `POST /github/` | обмен OAuth-`code` на наши JWT |

## Skills — `/api/skills/`

- `GET /skills/` — публичный справочник навыков. Внутри — `categories: ["PROGRAMMING", ...]` (список slug'ов). Фильтр `?category=SLUG` (несколько — через запятую), поиск `?search=`.
- `GET/POST /skill-requests/` — заявки на новый навык (`category` — свободный текст); список — только свои.
- `GET /skill-requests/moderation/` — очередь PENDING-заявок (модератор/админ, пагинировано).
- `POST /skill-requests/{id}/approve/` — одобрить: создаёт/переиспользует скилл и категорию.
- `POST /skill-requests/{id}/reject/` — отклонить.
- Повторный approve/reject и вообще переход не из PENDING → `400 {"status": ...}`.

## Profiles — `/api/profiles/`

- `GET /profiles/`, `GET /profiles/{id}/` — каталог профилей (все авторизованные).
- `PATCH /profiles/{id}/` — только свой профиль (иначе 403); create/destroy отключены (405).
- `/api/user-skills/` — CRUD своих навыков (`type`: TEACH/LEARN, `level`, `skill_categories` только для чтения).

## Friends — `/api/friends/`

- `GET /friends/` — друзья текущего юзера (пагинировано): `email`, `avatar_url`, `avg_rating`, `is_online`.
- `DELETE /friends/{user_id}/` — удалить дружбу (в обе стороны).
- `GET /friends/requests/?direction=incoming|outgoing` — заявки (пагинировано; без параметра — все свои).
- `POST /friends/requests/` `{to_user}` — отправить заявку; встречная PENDING-заявка автоматически принимается и создаёт дружбу (201).
- `POST /friends/requests/{id}/accept/` / `decline/` — решает получатель; `POST .../cancel/` — отменяет отправитель (ставит `CANCELLED`).
- Статусы: `PENDING` / `ACCEPTED` / `DECLINED` / `CANCELLED`. Переходы только из PENDING (иначе 400); заявка с заблокированной стороной не принимается/не отклоняется (400).

## Matches — `/api/matches/`

- `GET /matches/` — мэтчи текущего юзера: `score` по взаимным навыкам, друзья получают буст `FRIEND_BOOST=5000` и метку `is_friend: true`; внутри — списки `they_teach_me` / `i_teach_them` с `categories`. Кэш Redis, TTL 15 минут (инвалидация при изменении навыков/отзывов/дружбы).

## Прочее

- `/api/reviews/` — отзывы и пересчёт рейтинга профиля;
- `/api/certificates/` — сертификаты;
- `/api/session-logs/` — журнал онлайн-сессий;
- `GET /health/` — healthcheck.

---

# 📂 Структура репозитория

```text
SkillBridge/
│
├── apps/            # аккаунты, профили, навыки, мэтчи, отзывы,
│                    # сертификаты, сессии, сигналинг, common
├── config/          # settings, urls, asgi
├── templates/
│
├── .env.example
├── docker-compose.yml
├── Dockerfile
├── manage.py
├── pyproject.toml   # зависимости (uv) + ruff + pytest
│
└── README.md
```

Техническая документация команды — в Jira (проект KAN); `docs/` ведётся локально и в git не входит.

---

# 🚀 Быстрый запуск (docker)

```bash
git clone https://github.com/Ivan-Mor/SkillBridge.git
cd SkillBridge

cp .env.example .env          # при необходимости поправить переменные
docker compose up -d --build  # db, redis, minio, mailpit, web (daphne:8000)

docker compose run --rm web python manage.py migrate
docker compose run --rm web python manage.py createsuperuser
```

- API: http://localhost:8000/api/
- Swagger UI: http://localhost:8000/api/schema/swagger-ui/
- Mailpit (письма в dev): http://localhost:8025/
- MinIO: http://localhost:9001/

Линтер на хосте: `uv sync && uv run ruff check . && uv run ruff format`.
Тесты: `docker compose run --rm web pytest -q`.

---

# 🧩 Основные сущности

- User (accounts) — email-логин, роли (user/moderator/admin), карма
- UserProfile, UserSkill, FriendRequest (profiles)
- Skill, Category, SkillRequest (skills)
- Review (reviews)
- SessionLog (session_logs)
- Certificate (certificates)

---

# 👥 Команда

| Роль | Обязанности |
|------|-------------|
| Team Lead / Backend | Архитектура, API, code review |
| Backend Developer | Фичи, тесты, инфраструктура |

---

# 🗺 План развития

Готово: REST API (auth, профили, навыки, друзья, мэтчинг, отзывы, сертификаты, сессии), OAuth Google/GitHub, модерация навыков, капча, Swagger, WebSocket-сигналинг.

В работе: Telegram-логин, уведомления, избранное.

Далее: фронтенд, видеозвонки (PeerJS).

---

# 📜 Лицензия

Проект распространяется по лицензии MIT.

---

<div align="center">

Made with ❤️ using Django

</div>
