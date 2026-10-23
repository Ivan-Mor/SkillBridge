from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from celery import shared_task

User = get_user_model()


@shared_task
def ping() -> str:
    """Smoke-таск: проверить, что воркер поднят и берёт задачи из брокера."""
    return "pong"


@shared_task(
    autoretry_for=(OSError,),
    retry_backoff=True,
    max_retries=3,
)
def send_activation_email(user_id) -> None:
    """
    Письмо со ссылкой активации:
    <FRONTEND_URL>/activate?uid=<base64(pk)>&token=<...> — фронт читает
    query-параметры и шлёт POST /api/auth/activate/.

    Токен — default_token_generator: одноразовый, привязан к is_active/password,
    после активации старая ссылка инвалидируется сама.
    """
    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        return  # пользователь удалён между enqueue и выполнением — выходим

    # Уже активен (повторная отправка / race) — письмо не нужно.
    if user.is_active:
        return

    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    activation_url = f"{settings.FRONTEND_URL}/activate?uid={uid}&token={token}"

    context = {"activation_url": activation_url, "email": user.email}
    text_body = render_to_string("accounts/emails/activation.txt", context)
    html_body = render_to_string("accounts/emails/activation.html", context)

    msg = EmailMultiAlternatives(
        subject="Активация аккаунта SkillBridge",
        body=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[user.email],
    )
    msg.attach_alternative(html_body, "text/html")
    msg.send()


@shared_task(
    autoretry_for=(OSError,),
    retry_backoff=True,
    max_retries=3,
)
def send_password_reset_email(user_id) -> None:
    """
    Письмо со ссылкой сброса пароля:
    <FRONTEND_URL>/password-reset?uid=<base64(pk)>&token=<...>.

    Токен одноразовый: привязан к password, после set_password в confirm-view
    старая ссылка инвалидируется сама.
    """
    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        return

    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    reset_url = f"{settings.FRONTEND_URL}/password-reset?uid={uid}&token={token}"

    context = {"reset_url": reset_url, "email": user.email}
    text_body = render_to_string("accounts/emails/password_reset.txt", context)
    html_body = render_to_string("accounts/emails/password_reset.html", context)

    msg = EmailMultiAlternatives(
        subject="Сброс пароля SkillBridge",
        body=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[user.email],
    )
    msg.attach_alternative(html_body, "text/html")
    msg.send()
