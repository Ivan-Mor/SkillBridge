import pytest
from django.core import mail
from django.test import override_settings
from django.contrib.auth import get_user_model

from unittest.mock import patch

from notifications.models import Notification
from notifications.tasks import send_notification_email
from notifications.services import create_notification

pytestmark = pytest.mark.django_db


User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(
        email="notification@example.com",
        password="Pass1234!",
    )


@pytest.fixture
def notification(user):
    return Notification.objects.create(
        recipient=user,
        type=Notification.Type.FRIEND_REQUEST,
        payload={"friend_request_id": 1},
    )


@override_settings(
    MAILERS={
        "default": {
            "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
        },
    },
)
def test_send_friend_request_email(notification, user):
    send_notification_email(notification.pk)

    assert len(mail.outbox) == 1

    message = mail.outbox[0]
    assert message.to == [user.email]
    assert message.subject == "Новая заявка в друзья — SkillBridge"
    assert "новую заявку в друзья" in message.body
    assert len(message.alternatives) == 1


@override_settings(
    MAILERS={
        "default": {
            "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
        },
    },
)
def test_send_skill_request_approved_email(user):
    notification = Notification.objects.create(
        recipient=user,
        type=Notification.Type.SKILL_REQUEST_APPROVED,
        payload={"title": "Python"},
    )

    send_notification_email(notification.pk)

    assert len(mail.outbox) == 1
    assert "Python" in mail.outbox[0].body
    assert "одобрена" in mail.outbox[0].body


@pytest.mark.parametrize(
    "notification_type",
    [
        Notification.Type.SKILL_REQUEST_REJECTED,
        Notification.Type.NEW_MATCH,
    ],
)
@override_settings(
    MAILERS={
        "default": {
            "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
        },
    },
)
def test_send_other_notification_emails(user, notification_type):
    notification = Notification.objects.create(
        recipient=user,
        type=notification_type,
        payload={},
    )

    send_notification_email(notification.pk)

    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [user.email]


@pytest.mark.django_db
def test_missing_notification_does_not_send_email():
    send_notification_email(999999)

    assert len(mail.outbox) == 0


def test_notification_email_is_scheduled_after_commit(
    user,
    django_capture_on_commit_callbacks,
):
    with patch("notifications.services.send_notification_email.delay") as mock_delay:
        with django_capture_on_commit_callbacks(execute=True):
            notification = create_notification(
                recipient=user,
                notification_type=Notification.Type.FRIEND_REQUEST,
                payload={"friend_request_id": 1},
            )

            mock_delay.assert_not_called()

        mock_delay.assert_called_once_with(notification.pk)
