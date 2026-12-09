from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from celery import shared_task

from .models import Notification


@shared_task(
    autoretry_for=(OSError,),
    retry_backoff=True,
    max_retries=3,
)
def send_notification_email(notification_id) -> None:
    """Отправляет email о событии SkillBridge."""
    try:
        notification = Notification.objects.select_related("recipient").get(
            pk=notification_id,
        )
    except Notification.DoesNotExist:
        return

    recipient = notification.recipient
    payload = notification.payload

    if notification.type == Notification.Type.FRIEND_REQUEST:
        subject = "Новая заявка в друзья — SkillBridge"
        message = "Вам отправили новую заявку в друзья."
    elif notification.type == Notification.Type.SKILL_REQUEST_APPROVED:
        subject = "Заявка на навык одобрена — SkillBridge"
        message = f"Ваша заявка на навык «{payload.get('title', '')}» одобрена."
    elif notification.type == Notification.Type.SKILL_REQUEST_REJECTED:
        subject = "Заявка на навык отклонена — SkillBridge"
        message = f"Ваша заявка на навык «{payload.get('title', '')}» отклонена."
    elif notification.type == Notification.Type.NEW_MATCH:
        subject = "Новый мэтч — SkillBridge"
        message = "У вас появился новый мэтч в SkillBridge."
    else:
        return

    context = {
        "email": recipient.email,
        "message": message,
    }

    text_body = render_to_string(
        "notifications/emails/notification.txt",
        context,
    )
    html_body = render_to_string(
        "notifications/emails/notification.html",
        context,
    )

    msg = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[recipient.email],
    )
    msg.attach_alternative(html_body, "text/html")
    msg.send()
