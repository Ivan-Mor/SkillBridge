FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

RUN groupadd --gid 1000 app \
 && useradd --uid 1000 --gid app --create-home app \
 && mkdir -p /opt/venv && chown -R app:app /opt/venv

RUN pip install --no-cache-dir uv==0.11.16

COPY pyproject.toml uv.lock ./
# --dev: ставим dev-зависимости (pytest, ruff) для dev-контейнера.
# Для prod-сборки нужен отдельный Dockerfile.prod или multi-stage build.
RUN uv sync --frozen --dev

COPY . .

RUN chown -R app:app /app
USER app

EXPOSE 8000

# Daphne (ASGI): gunicorn/WSGI не апгрейдит HTTP до WebSocket.
CMD ["daphne", "-b", "0.0.0.0", "-p", "8000", "config.asgi:application"]
