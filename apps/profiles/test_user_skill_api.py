import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from profiles.models import UserSkill
from skills.models import Skill

User = get_user_model()

URL = "/api/user-skills/"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return User.objects.create_user(email="u@example.com", password="Pass1234!")


@pytest.fixture
def other_user(db):
    return User.objects.create_user(email="other@example.com", password="Pass1234!")


@pytest.fixture
def skill(db):
    return Skill.objects.create(title="Python", category=Skill.Category.PROGRAMMING)


@pytest.fixture
def authed_client(api_client, user):
    # force_authenticate — без реального login/JWT, удобно для unit-тестов.
    api_client.force_authenticate(user=user)
    return api_client


@pytest.mark.django_db
def test_create_user_skill(authed_client, user, skill):
    resp = authed_client.post(
        URL, {"skill": skill.pk, "type": "TEACH", "level": "EXPERT"}, format="json"
    )
    assert resp.status_code == 201
    assert resp.data["type"] == "TEACH"
    assert resp.data["level"] == "EXPERT"
    assert resp.data["skill_title"] == "Python"  # read-only display-поле
    assert user.skills.count() == 1


@pytest.mark.django_db
def test_create_duplicate_user_skill_type_400(authed_client, user, skill):
    authed_client.post(URL, {"skill": skill.pk, "type": "TEACH"}, format="json")
    resp = authed_client.post(URL, {"skill": skill.pk, "type": "TEACH"}, format="json")
    assert resp.status_code == 400  # UniqueConstraint(user, skill, type)


@pytest.mark.django_db
def test_same_skill_different_type_ok(authed_client, user, skill):
    # TEACH Python + LEARN Python — разные type → оба проходят (type в constraint).
    r1 = authed_client.post(URL, {"skill": skill.pk, "type": "TEACH"}, format="json")
    r2 = authed_client.post(URL, {"skill": skill.pk, "type": "LEARN"}, format="json")
    assert r1.status_code == 201
    assert r2.status_code == 201


@pytest.mark.django_db
def test_list_only_own_skills(authed_client, user, other_user, skill):
    # other_user имеет UserSkill — не должен попасть в list user'а.
    UserSkill.objects.create(user=other_user, skill=skill, type=UserSkill.Type.TEACH)
    authed_client.post(URL, {"skill": skill.pk, "type": "TEACH"}, format="json")

    resp = authed_client.get(URL)
    assert resp.status_code == 200
    assert resp.data["count"] == 1  # только свой


@pytest.mark.django_db
def test_update_level(authed_client, user, skill):
    create = authed_client.post(
        URL, {"skill": skill.pk, "type": "TEACH", "level": "BEGINNER"}, format="json"
    )
    pk = create.data["id"]
    resp = authed_client.patch(f"{URL}{pk}/", {"level": "EXPERT"}, format="json")
    assert resp.status_code == 200
    assert resp.data["level"] == "EXPERT"


@pytest.mark.django_db
def test_delete_own_skill(authed_client, user, skill):
    create = authed_client.post(
        URL, {"skill": skill.pk, "type": "TEACH"}, format="json"
    )
    pk = create.data["id"]
    resp = authed_client.delete(f"{URL}{pk}/")
    assert resp.status_code == 204


@pytest.mark.django_db
def test_cannot_access_other_user_skill(api_client, user, other_user, skill):
    # other_user создаёт UserSkill; user не может retrieve/update/delete → 404
    # (чужого нет в get_queryset, который фильтрует по user=request.user).
    us = UserSkill.objects.create(
        user=other_user, skill=skill, type=UserSkill.Type.TEACH
    )
    api_client.force_authenticate(user=user)
    assert api_client.get(f"{URL}{us.pk}/").status_code == 404
    assert (
        api_client.patch(
            f"{URL}{us.pk}/", {"level": "EXPERT"}, format="json"
        ).status_code
        == 404
    )
    assert api_client.delete(f"{URL}{us.pk}/").status_code == 404


@pytest.mark.django_db
def test_unauthenticated_401(api_client, skill):
    resp = api_client.post(URL, {"skill": skill.pk, "type": "TEACH"}, format="json")
    assert resp.status_code == 401


@pytest.mark.django_db
def test_user_field_ignored_from_request(authed_client, user, other_user, skill):
    # Клиент пытается подсунуть чужого user — игнорируется (perform_create
    # подставляет request.user). Создаётся для своего, не для other_user.
    resp = authed_client.post(
        URL, {"skill": skill.pk, "type": "TEACH", "user": other_user.pk}, format="json"
    )
    assert resp.status_code == 201
    assert user.skills.count() == 1
    assert other_user.skills.count() == 0
