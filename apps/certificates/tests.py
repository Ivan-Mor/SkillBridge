from django.core.files.uploadedfile import SimpleUploadedFile

from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from skills.models import Skill

from .models import Certificate

from io import BytesIO
from PIL import Image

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

        self.skill = Skill.objects.create(
            title="Python",
            category=Skill.Category.PROGRAMMING,
        )

        image = Image.new("RGB", (100, 100), color="red")

        buffer = BytesIO()
        image.save(buffer, format="PNG")

        self.image = SimpleUploadedFile(
            "certificate.png",
            buffer.getvalue(),
            content_type="image/png",
        )

        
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

        assert response.status_code == status.HTTP_201_CREATED

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

    def test_list_requires_authentication(self):
        """
        Неавторизованный пользователь не может получить список сертификатов.
        """

        response = self.client.get(
            "/api/certificates/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

