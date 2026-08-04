import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from skills.models import Skill

URL_LIST = reverse("skill-list")


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def skills(db):
    return [
        Skill.objects.create(title="Python", category=Skill.Category.PROGRAMMING),
        Skill.objects.create(title="English", category=Skill.Category.LANGUAGES),
        Skill.objects.create(title="Photoshop", category=Skill.Category.DESIGN),
    ]


@pytest.mark.django_db
def test_list_skills(api_client, skills):
    resp = api_client.get(URL_LIST)
    assert resp.status_code == 200
    assert resp.data["count"] == 3


@pytest.mark.django_db
def test_retrieve_skill(api_client, skills):
    resp = api_client.get(reverse("skill-detail", args=[skills[0].pk]))
    assert resp.status_code == 200
    assert resp.data["title"] == "Python"
    assert resp.data["category"] == Skill.Category.PROGRAMMING


@pytest.mark.django_db
def test_filter_by_category(api_client, skills):
    resp = api_client.get(f"{URL_LIST}?category=PROGRAMMING")
    assert resp.status_code == 200
    assert resp.data["count"] == 1
    assert resp.data["results"][0]["title"] == "Python"


@pytest.mark.django_db
def test_search_by_title(api_client, skills):
    resp = api_client.get(f"{URL_LIST}?search=python")
    assert resp.status_code == 200
    assert resp.data["count"] == 1
    assert resp.data["results"][0]["title"] == "Python"


@pytest.mark.django_db
def test_retrieve_nonexistent_404(api_client):
    resp = api_client.get(reverse("skill-detail", args=[99999]))
    assert resp.status_code == 404


@pytest.mark.django_db
def test_list_no_auth_required(api_client, skills):
    # Без Authorization — должно работать (AllowAny + authentication_classes=[]).
    resp = api_client.get(URL_LIST)
    assert resp.status_code == 200
