from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from profiles.models import UserProfile, UserSkill
from skills.models import Skill


class MeAPITest(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="user@example.com",
            password="StrongPassword123!",
        )

        self.profile = UserProfile.objects.create(
            user=self.user,
            bio="Test bio",
        )

        self.skill = Skill.objects.create(
            title="Python",
            category="PROGRAMMING",
        )

        self.url = "/api/auth/me/"