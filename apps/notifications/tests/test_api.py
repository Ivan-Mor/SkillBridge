import pytest
from rest_framework.test import APIClient

from accounts.models import User
from notifications.models import Notification


@pytest.mark.django_db
class TestNotificationsAPI:
    def setup_method(self):
        self.client = APIClient()

        self.user = User.objects.create_user(
            email="user@example.com",
            password="StrongPassword123!",
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="StrongPassword123!",
        )

        self.client.force_authenticate(user=self.user)

    def create_notification(self, recipient, **kwargs):
        defaults = {
            "type": Notification.Type.FRIEND_REQUEST,
            "payload": {"from_user_id": self.other_user.id},
        }
        defaults.update(kwargs)

        return Notification.objects.create(
            recipient=recipient,
            **defaults,
        )

    def test_list_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.get("/api/notifications/")

        assert response.status_code == 401

    def test_list_returns_only_own_notifications(self):
        own_notification = self.create_notification(self.user)
        self.create_notification(self.other_user)

        response = self.client.get("/api/notifications/")

        assert response.status_code == 200
        assert response.data["count"] == 1
        assert len(response.data["results"]) == 1
        assert response.data["results"][0]["id"] == own_notification.id

    def test_list_returns_notifications_in_descending_order(self):
        first = self.create_notification(self.user)
        second = self.create_notification(self.user)

        response = self.client.get("/api/notifications/")

        assert response.status_code == 200
        ids = [item["id"] for item in response.data["results"]]
        assert ids == [second.id, first.id]

    def test_list_uses_global_pagination(self):
        for _ in range(21):
            self.create_notification(self.user)

        response = self.client.get("/api/notifications/")

        assert response.status_code == 200
        assert response.data["count"] == 21
        assert len(response.data["results"]) == 20
        assert response.data["next"] is not None

    def test_read_notification(self):
        notification = self.create_notification(self.user)

        response = self.client.patch(
            f"/api/notifications/{notification.id}/read/",
        )

        assert response.status_code == 200
        assert response.data["is_read"] is True

        notification.refresh_from_db()
        assert notification.is_read is True

    def test_read_already_read_notification(self):
        notification = self.create_notification(
            self.user,
            is_read=True,
        )

        response = self.client.patch(
            f"/api/notifications/{notification.id}/read/",
        )

        assert response.status_code == 200
        assert response.data["is_read"] is True

    def test_read_other_users_notification_returns_404(self):
        notification = self.create_notification(self.other_user)

        response = self.client.patch(
            f"/api/notifications/{notification.id}/read/",
        )

        assert response.status_code == 404

        notification.refresh_from_db()
        assert notification.is_read is False

    def test_read_all_notifications(self):
        self.create_notification(self.user)
        self.create_notification(self.user)
        self.create_notification(
            self.user,
            is_read=True,
        )
        self.create_notification(self.other_user)

        response = self.client.post(
            "/api/notifications/read-all/",
        )

        assert response.status_code == 200
        assert response.data["updated_count"] == 2

        assert (
            Notification.objects.filter(
                recipient=self.user,
                is_read=False,
            ).count()
            == 0
        )

        assert (
            Notification.objects.filter(
                recipient=self.other_user,
                is_read=False,
            ).count()
            == 1
        )

    def test_read_all_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(
            "/api/notifications/read-all/",
        )

        assert response.status_code == 401
