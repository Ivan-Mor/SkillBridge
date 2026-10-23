from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from accounts.models import User
from profiles.serializers import FriendSerializer


@pytest.mark.django_db
class TestFriendSerializer:
    def setup_method(self):
        self.user = User.objects.create_user(
            email="friend@example.com",
            password="StrongPassword123!",
        )
        self.profile = self.user.profile

    def test_returns_required_fields(self):
        serializer = FriendSerializer(self.profile)

        assert serializer.data == {
            "id": self.profile.id,
            "email": "friend@example.com",
            "avatar_url": None,
            "avg_rating": "0.00",
            "is_online": False,
        }

    def test_avatar_url_returns_url(self, settings, tmp_path):
        settings.MEDIA_ROOT = tmp_path

        image = SimpleUploadedFile(
            "avatar.jpg",
            b"fake image content",
            content_type="image/jpeg",
        )
        self.profile.avatar.save("avatar.jpg", image, save=True)

        serializer = FriendSerializer(self.profile)

        assert serializer.data["avatar_url"] == self.profile.avatar.url

    def test_is_online_true_for_recent_last_seen(self):
        self.user.last_seen = timezone.now() - timedelta(minutes=4)
        self.user.save(update_fields=["last_seen"])

        serializer = FriendSerializer(self.profile)

        assert serializer.data["is_online"] is True

    def test_is_online_false_for_old_last_seen(self):
        self.user.last_seen = timezone.now() - timedelta(minutes=6)
        self.user.save(update_fields=["last_seen"])

        serializer = FriendSerializer(self.profile)

        assert serializer.data["is_online"] is False

    def test_is_online_false_when_last_seen_is_none(self):
        self.user.last_seen = None
        self.user.save(update_fields=["last_seen"])

        serializer = FriendSerializer(self.profile)

        assert serializer.data["is_online"] is False
