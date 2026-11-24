import pytest

from accounts.models import User
from notifications.models import Notification
from profiles.models import FriendRequest
from skills.models import SkillRequest


@pytest.mark.django_db
class TestFriendRequestNotifications:
    def setup_method(self):
        self.sender = User.objects.create_user(
            email="sender@example.com",
            password="StrongPassword123!",
        )
        self.recipient = User.objects.create_user(
            email="recipient@example.com",
            password="StrongPassword123!",
        )

    def test_new_pending_request_creates_notification(self):
        friend_request = FriendRequest.objects.create(
            from_user=self.sender,
            to_user=self.recipient,
            status=FriendRequest.Status.PENDING,
        )

        notification = Notification.objects.get(
            recipient=self.recipient,
        )

        assert notification.type == Notification.Type.FRIEND_REQUEST
        assert notification.payload == {
            "friend_request_id": friend_request.id,
            "from_user_id": self.sender.id,
        }

    def test_non_pending_request_does_not_create_notification(self):
        FriendRequest.objects.create(
            from_user=self.sender,
            to_user=self.recipient,
            status=FriendRequest.Status.DECLINED,
        )

        assert not Notification.objects.exists()

    def test_existing_request_update_does_not_create_notification(self):
        friend_request = FriendRequest.objects.create(
            from_user=self.sender,
            to_user=self.recipient,
            status=FriendRequest.Status.PENDING,
        )

        friend_request.status = FriendRequest.Status.ACCEPTED
        friend_request.save(update_fields=["status"])

        assert Notification.objects.count() == 1


@pytest.mark.django_db
class TestSkillRequestNotifications:
    def setup_method(self):
        self.user = User.objects.create_user(
            email="author@example.com",
            password="StrongPassword123!",
        )
        self.moderator = User.objects.create_user(
            email="moderator@example.com",
            password="StrongPassword123!",
            role=User.Role.MODERATOR,
        )

    def create_skill_request(self):
        return SkillRequest.objects.create(
            user=self.user,
            title="Python",
            category="PROGRAMMING",
        )

    def test_approved_request_creates_notification(self):
        skill_request = self.create_skill_request()

        skill_request.status = SkillRequest.Status.APPROVED
        skill_request.reviewed_by = self.moderator
        skill_request.save(
            update_fields=["status", "reviewed_by"],
        )

        notification = Notification.objects.get(
            recipient=self.user,
        )

        assert notification.type == Notification.Type.SKILL_REQUEST_APPROVED
        assert notification.payload == {
            "skill_request_id": skill_request.id,
            "title": "Python",
        }

    def test_rejected_request_creates_notification(self):
        skill_request = self.create_skill_request()

        skill_request.status = SkillRequest.Status.REJECTED
        skill_request.reviewed_by = self.moderator
        skill_request.save(
            update_fields=["status", "reviewed_by"],
        )

        notification = Notification.objects.get(
            recipient=self.user,
        )

        assert notification.type == Notification.Type.SKILL_REQUEST_REJECTED

    def test_pending_request_creation_does_not_create_notification(self):
        self.create_skill_request()

        assert not Notification.objects.exists()

    def test_repeated_save_does_not_create_duplicate_notification(self):
        skill_request = self.create_skill_request()

        skill_request.status = SkillRequest.Status.APPROVED
        skill_request.save(update_fields=["status"])

        skill_request.title = "Python Advanced"
        skill_request.save(update_fields=["title"])

        assert Notification.objects.count() == 1
