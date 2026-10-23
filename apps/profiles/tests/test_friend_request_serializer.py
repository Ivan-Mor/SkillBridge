import pytest
from rest_framework.test import APIRequestFactory

from accounts.models import User
from profiles.models import FriendRequest
from profiles.serializers import FriendRequestSerializer


@pytest.mark.django_db
class TestFriendRequestSerializer:
    def setup_method(self):
        self.user = User.objects.create_user(
            email="sender@example.com",
            password="StrongPassword123!",
        )
        self.target = User.objects.create_user(
            email="target@example.com",
            password="StrongPassword123!",
        )

        self.factory = APIRequestFactory()
        request = self.factory.post("/api/friends/requests/")
        request.user = self.user

        self.context = {"request": request}

    def test_valid_request(self):
        serializer = FriendRequestSerializer(
            data={"to_user": self.target.pk},
            context=self.context,
        )

        assert serializer.is_valid(), serializer.errors

    def test_from_user_is_read_only(self):
        serializer = FriendRequestSerializer(
            data={
                "from_user": self.target.pk,
                "to_user": self.target.pk,
            },
            context=self.context,
        )

        assert serializer.is_valid()

        assert "from_user" not in serializer.validated_data

    def test_self_request_is_invalid(self):
        serializer = FriendRequestSerializer(
            data={"to_user": self.user.pk},
            context=self.context,
        )

        assert not serializer.is_valid()
        assert "to_user" in serializer.errors

    def test_blocked_recipient_is_invalid(self):
        self.target.is_blocked = True
        self.target.save(update_fields=["is_blocked"])

        serializer = FriendRequestSerializer(
            data={"to_user": self.target.pk},
            context=self.context,
        )

        assert not serializer.is_valid()
        assert "to_user" in serializer.errors

    def test_duplicate_pending_request_is_invalid(self):
        FriendRequest.objects.create(
            from_user=self.user,
            to_user=self.target,
            status=FriendRequest.Status.PENDING,
        )

        serializer = FriendRequestSerializer(
            data={"to_user": self.target.pk},
            context=self.context,
        )

        assert not serializer.is_valid()
        assert "to_user" in serializer.errors

    def test_declined_request_can_be_sent_again(self):
        FriendRequest.objects.create(
            from_user=self.user,
            to_user=self.target,
            status=FriendRequest.Status.DECLINED,
        )

        serializer = FriendRequestSerializer(
            data={"to_user": self.target.pk},
            context=self.context,
        )

        assert serializer.is_valid(), serializer.errors
