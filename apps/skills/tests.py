import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from skills.models import Category, Skill

URL_LIST = reverse("skill-list")


@pytest.fixture
def api_client():
    return APIClient()


def _category(slug):
    """Категория из сида миграции 0004 (PROGRAMMING/LANGUAGES/DESIGN/...)."""
    return Category.objects.get(slug=slug)


@pytest.fixture
def skills(db):
    python = Skill.objects.create(title="Python")
    python.categories.add(_category("PROGRAMMING"))

    english = Skill.objects.create(title="English")
    english.categories.add(_category("LANGUAGES"))

    photoshop = Skill.objects.create(title="Photoshop")
    photoshop.categories.add(_category("DESIGN"))

    return [python, english, photoshop]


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
    assert resp.data["categories"] == ["PROGRAMMING"]


@pytest.mark.django_db
def test_filter_by_category(api_client, skills):
    resp = api_client.get(f"{URL_LIST}?category=PROGRAMMING")
    assert resp.status_code == 200
    assert resp.data["count"] == 1
    assert resp.data["results"][0]["title"] == "Python"


@pytest.mark.django_db
def test_filter_by_category_comma_separated(api_client, skills):
    resp = api_client.get(f"{URL_LIST}?category=PROGRAMMING,DESIGN")
    assert resp.status_code == 200
    assert resp.data["count"] == 2
    assert {item["title"] for item in resp.data["results"]} == {"Python", "Photoshop"}


@pytest.mark.django_db
def test_skill_can_have_multiple_categories(api_client, skills):
    # Один навык — несколько категорий; фильтр находит его по каждой из них.
    skills[0].categories.add(_category("MUSIC"))

    for slug in ("PROGRAMMING", "MUSIC"):
        resp = api_client.get(f"{URL_LIST}?category={slug}")
        assert resp.status_code == 200
        assert resp.data["count"] == 1
        assert resp.data["results"][0]["title"] == "Python"

    resp = api_client.get(reverse("skill-detail", args=[skills[0].pk]))
    assert sorted(resp.data["categories"]) == ["MUSIC", "PROGRAMMING"]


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
