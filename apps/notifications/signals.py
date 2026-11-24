from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from profiles.models import FriendRequest
from skills.models import SkillRequest

from .models import Notification
from .services import create_notification


@receiver(post_save, sender=FriendRequest)
def notify_friend_request(sender, instance, created, **kwargs):
    """Уведомляет пользователя о новой входящей заявке в друзья."""
    if not created or instance.status != FriendRequest.Status.PENDING:
        return

    create_notification(
        recipient=instance.to_user,
        notification_type=Notification.Type.FRIEND_REQUEST,
        payload={
            "friend_request_id": instance.id,
            "from_user_id": instance.from_user_id,
        },
    )


@receiver(pre_save, sender=SkillRequest)
def remember_skill_request_status(sender, instance, **kwargs):
    """Запоминает предыдущий статус заявки перед сохранением."""
    if not instance.pk:
        instance._previous_status = None
        return

    instance._previous_status = (
        SkillRequest.objects.filter(pk=instance.pk)
        .values_list("status", flat=True)
        .first()
    )


@receiver(post_save, sender=SkillRequest)
def notify_skill_request_decision(sender, instance, created, **kwargs):
    """Уведомляет автора об одобрении или отклонении заявки."""
    if created:
        return

    previous_status = getattr(instance, "_previous_status", None)

    if previous_status != SkillRequest.Status.PENDING:
        return

    notification_type = {
        SkillRequest.Status.APPROVED: Notification.Type.SKILL_REQUEST_APPROVED,
        SkillRequest.Status.REJECTED: Notification.Type.SKILL_REQUEST_REJECTED,
    }.get(instance.status)

    if notification_type is None:
        return

    create_notification(
        recipient=instance.user,
        notification_type=notification_type,
        payload={
            "skill_request_id": instance.id,
            "title": instance.title,
        },
    )
