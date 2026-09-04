import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User
from profiles.models import UserSkill
from skills.models import Skill

URL_ME = "/api/auth/me/"
PASSWORD = "StrongPassword123!"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return User.objects.create_user(
        email="user@example.com",
        password=PASSWORD,
    )


@pytest.fixture
def other_user(db):
    return User.objects.create_user(
        email="other@example.com",
        password=PASSWORD,
    )


@pytest.fixture
def skill(db):
    return Skill.objects.create(
        title="Python",
        category=Skill.Category.PROGRAMMING,
    )


def authenticate(api_client, user):
    access = str(AccessToken.for_user(user))
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")


@pytest.mark.django_db
def test_me_requires_authentication(api_client):
    resp = api_client.get(URL_ME)
    assert resp.status_code == 401


@pytest.mark.django_db
def test_me_returns_own_profile(api_client, user):
    user.profile.bio = "Test bio"
    user.profile.save(update_fields=["bio"])

    authenticate(api_client, user)
    resp = api_client.get(URL_ME)

    assert resp.status_code == 200
    assert resp.data["email"] == user.email
    assert resp.data["karma_debt"] == user.karma_debt
    assert resp.data["profile"]["bio"] == "Test bio"
    assert resp.data["skills"] == []


@pytest.mark.django_db
def test_me_excludes_other_users_skills(api_client, user, other_user, skill):
    UserSkill.objects.create(
        user=other_user,
        skill=skill,
        type=UserSkill.Type.TEACH,
    )

    authenticate(api_client, user)
    resp = api_client.get(URL_ME)

    assert resp.status_code == 200
    assert resp.data["skills"] == []


@pytest.mark.django_db
def test_me_includes_own_user_skill(api_client, user, skill):
    UserSkill.objects.create(
        user=user,
        skill=skill,
        type=UserSkill.Type.LEARN,
        level=UserSkill.Level.BEGINNER,
    )

    authenticate(api_client, user)
    resp = api_client.get(URL_ME)

    assert resp.status_code == 200
    assert len(resp.data["skills"]) == 1
    assert resp.data["skills"][0]["skill"] == skill.pk
    assert resp.data["skills"][0]["skill_title"] == "Python"
    assert resp.data["skills"][0]["type"] == UserSkill.Type.LEARN
