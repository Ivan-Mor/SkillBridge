from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
import pytest
from rest_framework.test import APIClient

from accounts.models import User
from certificates.models import Certificate
from skills.models import Skill


@pytest.mark.django_db
class TestProfileCertificatesField:
    """Поле certificates в GET /api/profiles/{id}/ — только verified."""

    def setup_method(self):
        self.client = APIClient()

        self.owner = User.objects.create_user(
            email="owner@example.com",
            password="StrongPassword123!",
        )
        self.viewer = User.objects.create_user(
            email="viewer@example.com",
            password="StrongPassword123!",
        )
        self.moderator = User.objects.create_user(
            email="moderator@example.com",
            password="StrongPassword123!",
            role=User.Role.MODERATOR,
        )

        self.skill = Skill.objects.create(title="Python")

    def _certificate(self, user, skill=None, **kwargs):
        buffer = BytesIO()
        Image.new("RGB", (100, 100), color="red").save(buffer, format="PNG")
        return Certificate.objects.create(
            user=user,
            skill=skill or self.skill,
            file=SimpleUploadedFile(
                "certificate.png",
                buffer.getvalue(),
                content_type="image/png",
            ),
            **kwargs,
        )

    def test_verified_certificate_visible_to_other_user(self):
        certificate = self._certificate(
            self.owner,
            is_verified=True,
            verified_by=self.moderator,
        )

        self.client.force_authenticate(self.viewer)

        response = self.client.get(f"/api/profiles/{self.owner.profile.id}/")

        assert response.status_code == 200
        assert response.data["certificates"] == [
            {
                "id": certificate.id,
                "skill_title": "Python",
                "verified_at": None,
                "file": certificate.file.url,
            }
        ]

    def test_unverified_certificate_hidden(self):
        self._certificate(self.owner)

        self.client.force_authenticate(self.viewer)

        response = self.client.get(f"/api/profiles/{self.owner.profile.id}/")

        assert response.status_code == 200
        assert response.data["certificates"] == []

    def test_only_verified_shown_when_mixed(self):
        verified = self._certificate(
            self.owner,
            is_verified=True,
            verified_by=self.moderator,
        )
        self._certificate(self.owner, skill=Skill.objects.create(title="Django"))

        self.client.force_authenticate(self.viewer)

        response = self.client.get(f"/api/profiles/{self.owner.profile.id}/")

        assert response.status_code == 200
        assert [item["id"] for item in response.data["certificates"]] == [verified.id]

    def test_own_profile_also_gets_verified_only(self):
        """Свой профиль через /api/profiles/{id}/ видит то же поле."""
        self._certificate(
            self.owner,
            is_verified=True,
            verified_by=self.moderator,
        )
        self._certificate(self.owner, skill=Skill.objects.create(title="Django"))

        self.client.force_authenticate(self.owner)

        response = self.client.get(f"/api/profiles/{self.owner.profile.id}/")

        assert response.status_code == 200
        assert len(response.data["certificates"]) == 1
