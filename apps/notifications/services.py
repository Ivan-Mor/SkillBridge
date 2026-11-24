from django.db import transaction

from .models import MatchSnapshot, Notification
from .tasks import send_notification_email


def create_notification(*, recipient, notification_type, payload):
    """Создаёт уведомление и планирует отправку email после commit."""
    notification = Notification.objects.create(
        recipient=recipient,
        type=notification_type,
        payload=payload,
    )

    transaction.on_commit(lambda: send_notification_email.delay(notification.pk))

    return notification


@transaction.atomic
def detect_new_matches(user, matches):
    """Создаёт уведомления о новых мэтчах относительно прошлого снимка."""
    candidate_ids = sorted(match["user"]["id"] for match in matches)

    snapshot, created = MatchSnapshot.objects.select_for_update().get_or_create(
        user=user,
        defaults={"candidate_ids": candidate_ids},
    )

    if created:
        return

    previous_ids = set(snapshot.candidate_ids)
    current_ids = set(candidate_ids)
    new_ids = current_ids - previous_ids

    for candidate_id in new_ids:
        create_notification(
            recipient=user,
            notification_type=Notification.Type.NEW_MATCH,
            payload={"candidate_id": candidate_id},
        )

    snapshot.candidate_ids = candidate_ids
    snapshot.save(update_fields=["candidate_ids", "updated_at"])
