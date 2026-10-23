from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from profiles.models import UserProfile

User = get_user_model()


class UserProfileAPITest(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="test@example.com",
            password="password123",
        )
        self.profile = self.user.profile

        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="password123",
        )
        self.other_profile = self.other_user.profile

    def test_profile_created_automatically(self):
        """Профиль автоматически создаётся при создании пользователя."""
        self.assertTrue(UserProfile.objects.filter(user=self.user).exists())

    def test_profiles_list_requires_authentication(self):
        """Список профилей доступен только авторизованным пользователям."""
        response = self.client.get("/api/profiles/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_get_profile(self):
        """Авторизованный пользователь может получить профиль."""
        self.client.force_authenticate(user=self.user)

        response = self.client.get(f"/api/profiles/{self.profile.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], self.user.email)

    def test_get_foreign_profile(self):
        """Чужой профиль доступен на просмотр (каталог профилей)."""
        self.client.force_authenticate(user=self.user)

        response = self.client.get(f"/api/profiles/{self.other_profile.id}/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], self.other_user.email)

    def test_update_bio(self):
        """Пользователь может изменить bio."""
        self.client.force_authenticate(user=self.user)

        response = self.client.patch(
            f"/api/profiles/{self.profile.id}/",
            {"bio": "Python developer"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.profile.refresh_from_db()
        self.assertEqual(self.profile.bio, "Python developer")

    def test_update_foreign_profile_returns_403(self):
        """Чужой профиль нельзя изменить."""
        self.client.force_authenticate(user=self.user)

        response = self.client.patch(
            f"/api/profiles/{self.other_profile.id}/",
            {"bio": "hacked"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.other_profile.refresh_from_db()
        self.assertNotEqual(self.other_profile.bio, "hacked")

    def test_create_profile_method_not_allowed(self):
        """Профиль создаётся сигналом — ручной POST отключён."""
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            "/api/profiles/",
            {"bio": "manual"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_delete_profile_method_not_allowed(self):
        """Профиль живёт вместе с аккаунтом — DELETE отключён."""
        self.client.force_authenticate(user=self.user)

        response = self.client.delete(f"/api/profiles/{self.other_profile.id}/")

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertTrue(UserProfile.objects.filter(pk=self.other_profile.pk).exists())
