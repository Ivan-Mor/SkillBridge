from datetime import timedelta
from unittest.mock import patch

import pytest
from django.db import IntegrityError
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from profiles.models import FriendRequest

@pytest.mark.django_db
class TestFriendsAPI:
    def setup_method(self):
        self.client = APIClient()

        self.user = User.objects.create_user(
            email="user@example.com",
            password="StrongPassword123!",
        )
        self.friend = User.objects.create_user(
            email="friend@example.com",
            password="StrongPassword123!",
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="StrongPassword123!",
        )

        self.user_profile = self.user.profile
        self.friend_profile = self.friend.profile
        self.other_profile = self.other_user.profile

        self.client.force_authenticate(user=self.user)

    def test_get_friends(self):
        self.user_profile.friends.add(self.friend_profile)
        self.friend_profile.friends.add(self.user_profile)

        response = self.client.get("/api/friends/")

        assert response.status_code == 200
        assert response.data["count"] == 1
        assert response.data["next"] is None
        assert response.data["previous"] is None
        assert response.data["results"] == [
            {
                "id": self.friend_profile.id,
                "email": "friend@example.com",
                "avatar_url": None,
                "avg_rating": "0.00",
                "is_online": False,
            }
        ]

    def test_get_friends_does_not_return_other_users(self):
        self.other_profile.friends.add(self.user_profile)

        response = self.client.get("/api/friends/")

        assert response.status_code == 200
        assert response.data["count"] == 0
        assert response.data["results"] == []

    def test_delete_friend_removes_relationship_both_directions(self):
        self.user_profile.friends.add(self.friend_profile)
        self.friend_profile.friends.add(self.user_profile)

        response = self.client.delete(
            f"/api/friends/{self.friend.id}/",
        )

        assert response.status_code == 204

        self.user_profile.refresh_from_db()
        self.friend_profile.refresh_from_db()

        assert not self.user_profile.friends.filter(
            pk=self.friend_profile.pk
        ).exists()
        assert not self.friend_profile.friends.filter(
            pk=self.user_profile.pk
        ).exists()

    def test_delete_non_friend_returns_404(self):
        response = self.client.delete(
            f"/api/friends/{self.friend.id}/",
        )

        assert response.status_code == 404

    def test_get_friends_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.get("/api/friends/")

        assert response.status_code == 401

    def test_delete_friend_requires_authentication(self):
        self.user_profile.friends.add(self.friend_profile)
        self.friend_profile.friends.add(self.user_profile)

        self.client.force_authenticate(user=None)

        response = self.client.delete(
            f"/api/friends/{self.friend.id}/",
        )

        assert response.status_code == 401

    def test_friend_is_online_when_last_seen_is_recent(self):
        self.friend.last_seen = timezone.now() - timezone.timedelta(minutes=4)
        self.friend.save(update_fields=["last_seen"])

        self.user_profile.friends.add(self.friend_profile)
        self.friend_profile.friends.add(self.user_profile)

        response = self.client.get("/api/friends/")

        assert response.status_code == 200
        assert response.data["results"][0]["is_online"] is True

    def test_create_friend_request(self):
        response = self.client.post(
            "/api/friends/requests/",
            {"to_user": self.friend.id},
            format="json",
        )

        assert response.status_code == 201
        assert response.data["from_user"] == self.user.id
        assert response.data["to_user"] == self.friend.id
        assert response.data["status"] == "PENDING"

        assert FriendRequest.objects.filter(
            from_user=self.user,
            to_user=self.friend,
            status=FriendRequest.Status.PENDING,
        ).exists()

    def test_get_incoming_friend_requests(self):
        FriendRequest.objects.create(
            from_user=self.friend,
            to_user=self.user,
            status=FriendRequest.Status.PENDING,
        )

        response = self.client.get(
            "/api/friends/requests/?direction=incoming",
        )

        assert response.status_code == 200
        assert response.data["count"] == 1
        assert len(response.data["results"]) == 1
        assert response.data["results"][0]["from_user"] == self.friend.id
        assert response.data["results"][0]["to_user"] == self.user.id
        assert response.data["results"][0]["status"] == "PENDING"

    def test_get_outgoing_friend_requests(self):
        FriendRequest.objects.create(
            from_user=self.user,
            to_user=self.friend,
            status=FriendRequest.Status.PENDING,
        )

        response = self.client.get(
            "/api/friends/requests/?direction=outgoing",
        )

        assert response.status_code == 200
        assert response.data["count"] == 1
        assert len(response.data["results"]) == 1
        assert response.data["results"][0]["from_user"] == self.user.id
        assert response.data["results"][0]["to_user"] == self.friend.id
        assert response.data["results"][0]["status"] == "PENDING"

    def test_invalid_friend_request_direction(self):
        response = self.client.get(
            "/api/friends/requests/?direction=invalid",
        )

        assert response.status_code == 400
        assert "direction" in response.data

    def test_duplicate_pending_friend_request_returns_400(self):
        FriendRequest.objects.create(
            from_user=self.user,
            to_user=self.friend,
            status=FriendRequest.Status.PENDING,
        )

        response = self.client.post(
            "/api/friends/requests/",
            {"to_user": self.friend.id},
            format="json",
        )

        assert response.status_code == 400

    def test_create_friend_request_to_self_returns_400(self):
        response = self.client.post(
            "/api/friends/requests/",
            {"to_user": self.user.id},
            format="json",
        )

        assert response.status_code == 400

    def test_create_friend_request_to_blocked_user_returns_400(self):
        self.friend.is_blocked = True
        self.friend.save(update_fields=["is_blocked"])

        response = self.client.post(
            "/api/friends/requests/",
            {"to_user": self.friend.id},
            format="json",
        )

        assert response.status_code == 400

    def test_create_friend_request_after_declined(self):
        FriendRequest.objects.create(
            from_user=self.user,
            to_user=self.friend,
            status=FriendRequest.Status.DECLINED,
        )

        response = self.client.post(
            "/api/friends/requests/",
            {"to_user": self.friend.id},
            format="json",
        )

        assert response.status_code == 201
        assert response.data["status"] == "PENDING"

        assert FriendRequest.objects.filter(
            from_user=self.user,
            to_user=self.friend,
            status=FriendRequest.Status.PENDING,
        ).exists()

    def test_create_friend_request_to_existing_friend_returns_400(self):
        self.user_profile.friends.add(self.friend_profile)
        self.friend_profile.friends.add(self.user_profile)

        response = self.client.post(
            "/api/friends/requests/",
            {"to_user": self.friend.id},
            format="json",
        )

        assert response.status_code == 400
        assert "to_user" in response.data

        assert not FriendRequest.objects.exists()

    def test_create_friend_request_with_accepted_request_returns_400(self):
        # Между пользователями уже есть ACCEPTED-заявка и они друзья:
        # повторная заявка не должна создаваться (guard до проверки PENDING).
        self.user_profile.friends.add(self.friend_profile)
        self.friend_profile.friends.add(self.user_profile)
        FriendRequest.objects.create(
            from_user=self.friend,
            to_user=self.user,
            status=FriendRequest.Status.ACCEPTED,
        )

        response = self.client.post(
            "/api/friends/requests/",
            {"to_user": self.friend.id},
            format="json",
        )

        assert response.status_code == 400
        assert "to_user" in response.data

        assert FriendRequest.objects.count() == 1

    def test_create_friend_request_race_duplicate_returns_400(self):
        # Гонка дублей: PENDING-заявка создаётся после validate, но до save.
        with patch.object(
            FriendRequest.objects,
            "create",
            side_effect=IntegrityError("duplicate key"),
        ):
            response = self.client.post(
                "/api/friends/requests/",
                {"to_user": self.friend.id},
                format="json",
            )

        assert response.status_code == 400
        assert response.data["to_user"] == (
            "Заявка этому пользователю уже отправлена."
        )
        assert not FriendRequest.objects.exists()


    def test_reciprocal_pending_request_auto_accepts(self):
        existing_request = FriendRequest.objects.create(
            from_user=self.friend,
            to_user=self.user,
            status=FriendRequest.Status.PENDING,
        )

        response = self.client.post(
            "/api/friends/requests/",
            {"to_user": self.friend.id},
            format="json",
        )

        assert response.status_code == 201

        existing_request.refresh_from_db()

        assert existing_request.status == FriendRequest.Status.ACCEPTED

        self.user_profile.refresh_from_db()
        self.friend_profile.refresh_from_db()

        assert self.user_profile.friends.filter(
            pk=self.friend_profile.pk
        ).exists()

        assert self.friend_profile.friends.filter(
            pk=self.user_profile.pk
        ).exists()

        assert not FriendRequest.objects.filter(
            from_user=self.user,
            to_user=self.friend,
            status=FriendRequest.Status.PENDING,
        ).exists()

    def test_accept_friend_request(self):
        friend_request = FriendRequest.objects.create(
            from_user=self.friend,
            to_user=self.user,
            status=FriendRequest.Status.PENDING,
        )

        response = self.client.post(
            f"/api/friends/requests/{friend_request.id}/accept/",
        )

        assert response.status_code == 200

        friend_request.refresh_from_db()
        assert friend_request.status == FriendRequest.Status.ACCEPTED

        self.user_profile.refresh_from_db()
        self.friend_profile.refresh_from_db()

        assert self.user_profile.friends.filter(
            pk=self.friend_profile.pk
        ).exists()
        assert self.friend_profile.friends.filter(
            pk=self.user_profile.pk
        ).exists()

    def test_foreign_user_cannot_accept_friend_request(self):
        friend_request = FriendRequest.objects.create(
            from_user=self.friend,
            to_user=self.other_user,
            status=FriendRequest.Status.PENDING,
        )

        response = self.client.post(
            f"/api/friends/requests/{friend_request.id}/accept/",
        )

        assert response.status_code == 404

    def test_sender_cannot_accept_friend_request(self):
        friend_request = FriendRequest.objects.create(
            from_user=self.user,
            to_user=self.friend,
            status=FriendRequest.Status.PENDING,
        )

        response = self.client.post(
            f"/api/friends/requests/{friend_request.id}/accept/",
        )

        assert response.status_code == 403

    def test_decline_friend_request(self):
        friend_request = FriendRequest.objects.create(
            from_user=self.friend,
            to_user=self.user,
            status=FriendRequest.Status.PENDING,
        )

        response = self.client.post(
            f"/api/friends/requests/{friend_request.id}/decline/",
        )

        assert response.status_code == 200

        friend_request.refresh_from_db()

        assert friend_request.status == FriendRequest.Status.DECLINED

        self.user_profile.refresh_from_db()
        self.friend_profile.refresh_from_db()

        assert not self.user_profile.friends.filter(
            pk=self.friend_profile.pk
        ).exists()

    def test_sender_cannot_decline_friend_request(self):
        friend_request = FriendRequest.objects.create(
            from_user=self.user,
            to_user=self.friend,
            status=FriendRequest.Status.PENDING,
        )

        response = self.client.post(
            f"/api/friends/requests/{friend_request.id}/decline/",
        )

        assert response.status_code == 403

    def test_cancel_friend_request(self):
        friend_request = FriendRequest.objects.create(
            from_user=self.user,
            to_user=self.friend,
            status=FriendRequest.Status.PENDING,
        )

        response = self.client.post(
            f"/api/friends/requests/{friend_request.id}/cancel/",
        )

        assert response.status_code == 200
        assert response.data["status"] == "CANCELLED"

        friend_request.refresh_from_db()

        assert friend_request.status == FriendRequest.Status.CANCELLED

    def test_cancel_is_distinct_from_decline(self):
        # CANCELLED (отправитель) ≠ DECLINED (получатель): статистика
        # и фильтры должны их различать.
        cancelled = FriendRequest.objects.create(
            from_user=self.user,
            to_user=self.friend,
            status=FriendRequest.Status.CANCELLED,
        )
        declined = FriendRequest.objects.create(
            from_user=self.other_user,
            to_user=self.user,
            status=FriendRequest.Status.DECLINED,
        )

        assert cancelled.status != declined.status

    def test_accept_when_sender_blocked_returns_400(self):
        # Отправителя заблокировали после отправки заявки: дружбу
        # с заблокированным создавать нельзя.
        friend_request = FriendRequest.objects.create(
            from_user=self.friend,
            to_user=self.user,
            status=FriendRequest.Status.PENDING,
        )
        self.friend.is_blocked = True
        self.friend.save(update_fields=["is_blocked"])

        response = self.client.post(
            f"/api/friends/requests/{friend_request.id}/accept/",
        )

        assert response.status_code == 400

        friend_request.refresh_from_db()
        assert friend_request.status == FriendRequest.Status.PENDING

    def test_accept_when_recipient_blocked_returns_400(self):
        # Получателя заблокировали после отправки заявки: действующий
        # access-токен ещё жив (KAN-114 режет только логин/refresh).
        friend_request = FriendRequest.objects.create(
            from_user=self.friend,
            to_user=self.user,
            status=FriendRequest.Status.PENDING,
        )
        self.user.is_blocked = True
        self.user.save(update_fields=["is_blocked"])

        response = self.client.post(
            f"/api/friends/requests/{friend_request.id}/accept/",
        )

        assert response.status_code == 400

    def test_decline_when_sender_blocked_returns_400(self):
        friend_request = FriendRequest.objects.create(
            from_user=self.friend,
            to_user=self.user,
            status=FriendRequest.Status.PENDING,
        )
        self.friend.is_blocked = True
        self.friend.save(update_fields=["is_blocked"])

        response = self.client.post(
            f"/api/friends/requests/{friend_request.id}/decline/",
        )

        assert response.status_code == 400

        friend_request.refresh_from_db()
        assert friend_request.status == FriendRequest.Status.PENDING

    def test_recipient_cannot_cancel_friend_request(self):
        friend_request = FriendRequest.objects.create(
            from_user=self.friend,
            to_user=self.user,
            status=FriendRequest.Status.PENDING,
        )

        response = self.client.post(
            f"/api/friends/requests/{friend_request.id}/cancel/",
        )

        assert response.status_code == 403

    def test_full_friendship_cycle(self):
        # 1. Отправляем заявку
        response = self.client.post(
            "/api/friends/requests/",
            {"to_user": self.friend.id},
            format="json",
        )

        assert response.status_code == 201
        request_id = response.data["id"]

        # 2. Теперь авторизуемся как получатель
        self.client.force_authenticate(user=self.friend)

        response = self.client.post(
            f"/api/friends/requests/{request_id}/accept/",
        )

        assert response.status_code == 200
        assert response.data["status"] == "ACCEPTED"

        # 3. Проверяем друзей
        response = self.client.get("/api/friends/")

        assert response.status_code == 200
        assert response.data["count"] == 1
        assert len(response.data["results"]) == 1
        assert response.data["results"][0]["email"] == self.user.email

        # 4. Удаляем друга
        response = self.client.delete(
            f"/api/friends/{self.user.id}/",
        )

        assert response.status_code == 204

        # 5. Дружбы больше нет
        response = self.client.get("/api/friends/")

        assert response.status_code == 200
        assert response.data["count"] == 0
        assert response.data["results"] == []

    def test_friend_requests_require_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.get("/api/friends/requests/")

        assert response.status_code == 401

    def test_create_friend_request_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(
            "/api/friends/requests/",
            {"to_user": self.friend.id},
            format="json",
        )

        assert response.status_code == 401

    def test_cannot_accept_already_accepted_request(self):
        friend_request = FriendRequest.objects.create(
            from_user=self.friend,
            to_user=self.user,
            status=FriendRequest.Status.ACCEPTED,
        )

        response = self.client.post(
            f"/api/friends/requests/{friend_request.id}/accept/",
        )

        assert response.status_code == 400

    def test_cannot_accept_declined_request(self):
        friend_request = FriendRequest.objects.create(
            from_user=self.friend,
            to_user=self.user,
            status=FriendRequest.Status.DECLINED,
        )

        response = self.client.post(
            f"/api/friends/requests/{friend_request.id}/accept/",
        )

        assert response.status_code == 400

    def test_cannot_decline_already_declined_request(self):
        friend_request = FriendRequest.objects.create(
            from_user=self.friend,
            to_user=self.user,
            status=FriendRequest.Status.DECLINED,
        )

        response = self.client.post(
            f"/api/friends/requests/{friend_request.id}/decline/",
        )

        assert response.status_code == 400
