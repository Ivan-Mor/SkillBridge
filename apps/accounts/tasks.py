from celery import shared_task


@shared_task
def ping() -> str:
    """Smoke-таск: проверить, что воркер поднят и берёт задачи из брокера."""
    return "pong"
