from datetime import timedelta
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from skills.models import Skill

from .models import Certificate


class CertificateAPITest(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="user@test.com",
            password="password123",
        )

        self.moderator = User.objects.create_user(
            email="moderator@test.com",
            password="password123",
            role=User.Role.MODERATOR,
        )

        self.admin = User.objects.create_user(
            email="admin@test.com",
            password="password123",
            role=User.Role.ADMIN,
        )

        self.skill = Skill.objects.create(
            title="Python",
        )

        image = Image.new("RGB", (100, 100), color="red")

        buffer = BytesIO()
        image.save(buffer, format="PNG")

        self.image = SimpleUploadedFile(
            "certificate.png",
            buffer.getvalue(),
            content_type="image/png",
        )

    def _png(self, name="upload.png", size=(100, 100), color="red"):
        """Свежий PNG (метод переиспользовал self.image — стрим пуст)."""
        buffer = BytesIO()
        Image.new("RGB", size, color=color).save(buffer, format="PNG")
        return SimpleUploadedFile(
            name,
            buffer.getvalue(),
            content_type="image/png",
        )

    def test_user_cannot_verify_certificate(self):
        """
        Обычный пользователь не может подтвердить сертификат.
        """

        certificate = Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
        )

        self.client.force_authenticate(self.user)

        response = self.client.post(f"/api/certificates/{certificate.id}/verify/")

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        certificate.refresh_from_db()

        self.assertFalse(certificate.is_verified)
        self.assertIsNone(certificate.verified_by)
        self.assertIsNone(certificate.verified_at)

    def test_create_certificate(self):
        """
        Авторизованный пользователь может загрузить сертификат.
        """

        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/api/certificates/",
            {
                "skill": self.skill.id,
                "file": self.image,
            },
            format="multipart",
        )

        print("STATUS:", response.status_code)
        print("DATA:", response.data)

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        certificate = Certificate.objects.get()

        self.assertEqual(certificate.user, self.user)
        self.assertEqual(certificate.skill, self.skill)
        self.assertFalse(certificate.is_verified)

    def test_list_requires_authentication(self):
        """
        Неавторизованный пользователь не может получить список сертификатов.
        """

        response = self.client.get("/api/certificates/")

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_list_returns_only_own_certificates(self):
        """
        Пользователь видит только свои сертификаты.
        """
        Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
        )

        other_skill = Skill.objects.create(
            title="Django",
        )

        Certificate.objects.create(
            user=self.moderator,
            skill=other_skill,
            file=self.image,
        )

        self.client.force_authenticate(self.user)

        response = self.client.get("/api/certificates/")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            len(response.data["results"]),
            1,
        )

        self.assertEqual(
            response.data["results"][0]["user"],
            self.user.email,
        )

    def test_retrieve_other_users_unverified_certificate_returns_404(self):
        """
        Чужой неподтверждённый сертификат недоступен.
        """

        certificate = Certificate.objects.create(
            user=self.moderator,
            skill=self.skill,
            file=self.image,
            is_verified=False,
        )

        self.client.force_authenticate(self.user)

        response = self.client.get(
            f"/api/certificates/{certificate.id}/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_retrieve_other_users_verified_certificate_returns_200(self):
        """
        Пользователь может посмотреть подтверждённый сертификат другого пользователя.
        """
        certificate = Certificate.objects.create(
            user=self.moderator,
            skill=self.skill,
            file=self.image,
            is_verified=True,
            verified_by=self.moderator,
        )

        self.client.force_authenticate(self.user)

        response = self.client.get(f"/api/certificates/{certificate.id}/")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["id"],
            certificate.id,
        )

        self.assertTrue(response.data["is_verified"])

    def test_moderator_can_verify_certificate(self):
        """
        Модератор может подтвердить сертификат.
        """

        certificate = Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
        )

        self.client.force_authenticate(self.moderator)

        response = self.client.post(f"/api/certificates/{certificate.id}/verify/")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        certificate.refresh_from_db()

        self.assertTrue(certificate.is_verified)

        self.assertEqual(
            certificate.verified_by,
            self.moderator,
        )

        self.assertIsNotNone(
            certificate.verified_at,
        )

    def test_moderator_can_reject_certificate(self):
        """
        Модератор может отклонить сертификат.
        """

        certificate = Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
            is_verified=True,
            verified_by=self.moderator,
        )

        self.client.force_authenticate(self.moderator)

        response = self.client.post(f"/api/certificates/{certificate.id}/reject/")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        certificate.refresh_from_db()

        self.assertFalse(certificate.is_verified)
        self.assertIsNone(certificate.verified_by)
        self.assertIsNone(certificate.verified_at)

    def test_duplicate_certificate_returns_400(self):
        """
        Пользователь не может создать два сертификата
        для одного и того же навыка.
        """

        Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
        )

        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/api/certificates/",
            {
                "skill": self.skill.id,
                "file": self._png("duplicate.png"),
            },
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn("skill", response.data)

    def test_create_certificate_file_too_large_returns_400(self):
        """Лимит 5 МБ проверяется до сохранения в S3."""
        self.client.force_authenticate(self.user)

        # PNG 2500x2500 со случайным шумом стабильно весит >5 МБ.
        import io
        import random

        rng = random.Random(42)
        noisy = Image.frombytes(
            "RGB",
            (2500, 2500),
            rng.randbytes(2500 * 2500 * 3),
        )
        buffer = io.BytesIO()
        noisy.save(buffer, format="PNG")
        assert buffer.getbuffer().nbytes > 5 * 1024 * 1024

        response = self.client.post(
            "/api/certificates/",
            {
                "skill": self.skill.id,
                "file": SimpleUploadedFile(
                    "huge.png",
                    buffer.getvalue(),
                    content_type="image/png",
                ),
            },
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn("file", response.data)

    def test_create_certificate_pixel_bomb_returns_400(self):
        """Маленький по байтам, но огромный по мегапикселям файл → 400, не 500."""
        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/api/certificates/",
            {
                "skill": self.skill.id,
                "file": self._png("bomb.png", size=(5000, 5000), color="white"),
            },
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_create_certificate_without_file_returns_400(self):
        """
        Нельзя создать сертификат без файла.
        """

        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/api/certificates/",
            {
                "skill": self.skill.id,
            },
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_user_can_update_own_unverified_certificate(self):
        """
        Пользователь может изменить свой неподтверждённый сертификат.
        """

        certificate = Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
        )

        new_image = Image.new("RGB", (100, 100), color="blue")

        buffer = BytesIO()
        new_image.save(buffer, format="PNG")

        new_file = SimpleUploadedFile(
            "updated_certificate.png",
            buffer.getvalue(),
            content_type="image/png",
        )

        self.client.force_authenticate(self.user)

        response = self.client.patch(
            f"/api/certificates/{certificate.id}/",
            {
                "file": new_file,
            },
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        certificate.refresh_from_db()

        self.assertFalse(certificate.is_verified)

    def test_user_cannot_update_other_users_certificate(self):
        """
        Пользователь не может изменить чужой сертификат.
        """

        certificate = Certificate.objects.create(
            user=self.moderator,
            skill=self.skill,
            file=self.image,
        )

        self.client.force_authenticate(self.user)

        response = self.client.patch(
            f"/api/certificates/{certificate.id}/",
            {
                "skill": self.skill.id,
            },
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_user_cannot_update_verified_certificate(self):
        """
        Пользователь не может изменить уже подтверждённый сертификат.
        """

        certificate = Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
            is_verified=True,
            verified_by=self.moderator,
        )

        self.client.force_authenticate(self.user)

        response = self.client.patch(
            f"/api/certificates/{certificate.id}/",
            {
                "skill": self.skill.id,
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        certificate.refresh_from_db()

        self.assertTrue(certificate.is_verified)
        self.assertEqual(
            certificate.verified_by,
            self.moderator,
        )

    def test_user_can_delete_own_certificate(self):
        """
        Пользователь может удалить свой сертификат.
        """

        certificate = Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
        )

        self.client.force_authenticate(self.user)

        response = self.client.delete(
            f"/api/certificates/{certificate.id}/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_204_NO_CONTENT,
        )

        self.assertFalse(
            Certificate.objects.filter(
                id=certificate.id,
            ).exists()
        )

    def test_user_cannot_delete_other_users_certificate(self):
        """
        Обычный пользователь не может удалить чужой сертификат.
        """

        certificate = Certificate.objects.create(
            user=self.moderator,
            skill=self.skill,
            file=self.image,
        )

        self.client.force_authenticate(self.user)

        response = self.client.delete(
            f"/api/certificates/{certificate.id}/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.assertTrue(
            Certificate.objects.filter(
                id=certificate.id,
            ).exists()
        )

    def test_moderator_can_delete_other_users_certificate(self):
        """
        Модератор может удалить чужой сертификат.
        """

        certificate = Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
        )

        self.client.force_authenticate(self.moderator)

        response = self.client.delete(
            f"/api/certificates/{certificate.id}/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_204_NO_CONTENT,
        )

        self.assertFalse(
            Certificate.objects.filter(
                id=certificate.id,
            ).exists()
        )

    def test_user_cannot_reject_certificate(self):
        """
        Обычный пользователь не может отклонить сертификат.
        """

        certificate = Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
            is_verified=True,
            verified_by=self.moderator,
        )

        self.client.force_authenticate(self.user)

        response = self.client.post(
            f"/api/certificates/{certificate.id}/reject/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        certificate.refresh_from_db()

        self.assertTrue(certificate.is_verified)
        self.assertEqual(
            certificate.verified_by,
            self.moderator,
        )

    def test_admin_can_verify_certificate(self):
        """
        Администратор может подтвердить сертификат.
        """

        certificate = Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
        )

        self.client.force_authenticate(self.admin)

        response = self.client.post(
            f"/api/certificates/{certificate.id}/verify/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        certificate.refresh_from_db()

        self.assertTrue(certificate.is_verified)
        self.assertEqual(
            certificate.verified_by,
            self.admin,
        )
        self.assertIsNotNone(
            certificate.verified_at,
        )

    def test_admin_can_reject_certificate(self):
        """
        Администратор может отклонить сертификат.
        """

        certificate = Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
            is_verified=True,
            verified_by=self.moderator,
        )

        self.client.force_authenticate(self.admin)

        response = self.client.post(
            f"/api/certificates/{certificate.id}/reject/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        certificate.refresh_from_db()

        self.assertFalse(certificate.is_verified)
        self.assertIsNone(certificate.verified_by)
        self.assertIsNone(certificate.verified_at)

    def test_retrieve_nonexistent_certificate_returns_404(self):
        """
        Запрос несуществующего сертификата возвращает 404.
        """

        self.client.force_authenticate(self.user)

        response = self.client.get(
            "/api/certificates/999999/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_moderator_can_verify_already_verified_certificate(self):
        """
        Проверяем поведение при повторном подтверждении сертификата.
        """

        certificate = Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
            is_verified=True,
            verified_by=self.moderator,
        )

        self.client.force_authenticate(self.moderator)

        response = self.client.post(
            f"/api/certificates/{certificate.id}/verify/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        certificate.refresh_from_db()

        self.assertTrue(certificate.is_verified)

    def test_update_certificate_to_duplicate_skill_returns_400(self):
        """
        Нельзя изменить сертификат на навык,
        для которого уже существует другой сертификат пользователя.
        """

        django_skill = Skill.objects.create(
            title="Django",
        )

        Certificate.objects.create(
            user=self.user,
            skill=django_skill,
            file=self.image,
        )

        certificate = Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
        )

        self.client.force_authenticate(self.user)

        response = self.client.patch(
            f"/api/certificates/{certificate.id}/",
            {
                "skill": django_skill.id,
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_user_can_update_rejected_certificate(self):
        """
        После отклонения сертификат снова можно изменить.
        """

        certificate = Certificate.objects.create(
            user=self.user,
            skill=self.skill,
            file=self.image,
            is_verified=False,
            verified_by=None,
            verified_at=None,
        )

        self.client.force_authenticate(self.user)

        new_image = Image.new("RGB", (100, 100), color="blue")

        buffer = BytesIO()
        new_image.save(buffer, format="PNG")

        new_file = SimpleUploadedFile(
            "rejected_certificate_updated.png",
            buffer.getvalue(),
            content_type="image/png",
        )

        response = self.client.patch(
            f"/api/certificates/{certificate.id}/",
            {
                "file": new_file,
            },
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        certificate.refresh_from_db()

        self.assertFalse(certificate.is_verified)

    def test_create_certificate_with_invalid_file_returns_400(self):
        """
        Нельзя загрузить файл, который не является изображением.
        """

        invalid_file = SimpleUploadedFile(
            "certificate.txt",
            b"This is not an image.",
            content_type="text/plain",
        )

        self.client.force_authenticate(self.user)

        response = self.client.post(
            "/api/certificates/",
            {
                "skill": self.skill.id,
                "file": invalid_file,
            },
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )


class PrivateStorageTest(APITestCase):
    """Сертификаты уходят в приватное хранилище с подписанными URL."""

    def test_private_media_storage_selects_s3_when_enabled(self):
        from django.test import override_settings

        from .storages import PrivateS3Storage, private_media_storage

        # Без S3 (dev без docker, тесты) — файловая система.
        with override_settings(USE_S3=False):
            storage = private_media_storage()
            self.assertNotIsInstance(storage, PrivateS3Storage)

        # При USE_S3 — приватный S3: подписи включены, несмотря на
        # глобальный AWS_QUERYSTRING_AUTH=False (публичные аватары).
        with override_settings(USE_S3=True):
            storage = private_media_storage()
            self.assertIsInstance(storage, PrivateS3Storage)
            self.assertTrue(storage.querystring_auth)
            self.assertEqual(storage.querystring_expire, 3600)


class CertificatePendingQueueTest(APITestCase):
    """GET /api/certificates/pending/ — очередь модерации."""

    def setUp(self):
        self.user = User.objects.create_user(
            email="user@test.com",
            password="password123",
        )

        self.other_user = User.objects.create_user(
            email="other@test.com",
            password="password123",
        )

        self.moderator = User.objects.create_user(
            email="moderator@test.com",
            password="password123",
            role=User.Role.MODERATOR,
        )

        self.admin = User.objects.create_user(
            email="admin@test.com",
            password="password123",
            role=User.Role.ADMIN,
        )

        self.skill = Skill.objects.create(
            title="Python",
        )

    def _certificate(self, user, **kwargs):
        buffer = BytesIO()
        Image.new("RGB", (100, 100), color="red").save(buffer, format="PNG")
        return Certificate.objects.create(
            user=user,
            skill=self.skill,
            file=SimpleUploadedFile(
                "certificate.png",
                buffer.getvalue(),
                content_type="image/png",
            ),
            **kwargs,
        )

    def test_pending_requires_authentication(self):
        """
        Очередь недоступна без авторизации.
        """
        response = self.client.get("/api/certificates/pending/")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_pending_forbidden_for_regular_user(self):
        """
        Обычному пользователю очередь недоступна (403).
        """
        self._certificate(self.user)

        self.client.force_authenticate(self.user)

        response = self.client.get("/api/certificates/pending/")

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_pending_returns_unverified_of_all_users_oldest_first(self):
        """
        Модератор видит только неверифицированные сертификаты
        всех пользователей, старые сверху.
        """
        old = self._certificate(self.user)
        verified = self._certificate(
            self.moderator,
            is_verified=True,
            verified_by=self.admin,
            verified_at=timezone.now(),
        )
        fresh = self._certificate(self.other_user)

        # auto_now_add не даёт задать created_at при create — сдвигаем update'ом.
        now = timezone.now()
        Certificate.objects.filter(pk=old.pk).update(
            created_at=now - timedelta(hours=1),
        )
        Certificate.objects.filter(pk=fresh.pk).update(
            created_at=now - timedelta(minutes=5),
        )

        self.client.force_authenticate(self.moderator)

        response = self.client.get("/api/certificates/pending/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertEqual(
            [item["id"] for item in response.data["results"]],
            [old.id, fresh.id],
        )
        self.assertNotIn(verified.id, [item["id"] for item in response.data["results"]])

    def test_pending_allowed_for_admin(self):
        """
        Администратор тоже видит очередь.
        """
        certificate = self._certificate(self.user)

        self.client.force_authenticate(self.admin)

        response = self.client.get("/api/certificates/pending/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["user"], certificate.user.email)
        self.assertFalse(response.data["results"][0]["is_verified"])
