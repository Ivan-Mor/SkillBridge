import pytest

from accounts.models import User
from notifications.models import MatchSnapshot, Notification
from notifications.services import detect_new_matches


def make_matches(*user_ids):
    return [{"user": {"id": user_id}} for user_id in user_ids]


@pytest.mark.django_db
class TestMatchNotifications:
    def setup_method(self):
        self.user = User.objects.create_user(
            email="user@example.com",
            password="StrongPassword123!",
        )

    def test_first_snapshot_does_not_create_notifications(self):
        detect_new_matches(self.user, make_matches(2, 3))

        snapshot = MatchSnapshot.objects.get(user=self.user)

        assert snapshot.candidate_ids == [2, 3]
        assert not Notification.objects.filter(
            recipient=self.user,
            type=Notification.Type.NEW_MATCH,
        ).exists()

    def test_new_candidate_creates_notification(self):
        detect_new_matches(self.user, make_matches(2, 3))
        detect_new_matches(self.user, make_matches(2, 3, 4))

        notification = Notification.objects.get(
            recipient=self.user,
            type=Notification.Type.NEW_MATCH,
        )

        assert notification.payload == {"candidate_id": 4}

    def test_repeated_snapshot_does_not_create_duplicates(self):
        matches = make_matches(2, 3)

        detect_new_matches(self.user, matches)
        detect_new_matches(self.user, matches)
        detect_new_matches(self.user, matches)

        assert not Notification.objects.filter(
            recipient=self.user,
            type=Notification.Type.NEW_MATCH,
        ).exists()

    def test_returned_candidate_creates_new_notification(self):
        detect_new_matches(self.user, make_matches(2, 3))
        detect_new_matches(self.user, make_matches(3))
        detect_new_matches(self.user, make_matches(2, 3))

        notifications = Notification.objects.filter(
            recipient=self.user,
            type=Notification.Type.NEW_MATCH,
        )

        assert notifications.count() == 1
        assert notifications.get().payload == {"candidate_id": 2}

    def test_empty_snapshot(self):
        detect_new_matches(self.user, make_matches(2, 3))
        detect_new_matches(self.user, [])

        snapshot = MatchSnapshot.objects.get(user=self.user)

        assert snapshot.candidate_ids == []
        assert not Notification.objects.filter(
            recipient=self.user,
            type=Notification.Type.NEW_MATCH,
        ).exists()
