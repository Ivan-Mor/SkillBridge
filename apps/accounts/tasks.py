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


@shared_task
def send_activation_email(user_id) -> None:
    """
    Отправить письмо со ссылкой активации аккаунта.

    Токен — Django default_token_generator (PasswordResetTokenGenerator):
    одноразовый, привязан к is_active/password/last_login user'a. После
    активации (is_active=True) токен автоматически инвалидируется —
    повторный клик по старой ссылке даст 400 в ActivateView.

    Ссылка: <FRONTEND_URL>/activate?uid=<base64(pk)>&token=<...>. Фронт
    читает query-параметры и шлёт POST /api/auth/activate/ (решение 1.4.2).
    """
    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        return  # пользователь удалён между enqueue и выполнением — выходим

    # Если уже активен (повторная отправка / race) — письмо не нужно.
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


@shared_task
def send_password_reset_email(user_id) -> None:
    """
    Отправить письмо со ссылкой сброса пароля.

    Токен — default_token_generator (PasswordResetTokenGenerator), одноразовый:
    после set_password в confirm-view токен автоматически инвалидируется
    (PasswordResetTokenGenerator привязан к password user'а).

    Ссылка: <FRONTEND_URL>/password-reset?uid=<base64(pk)>&token=<...>.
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
