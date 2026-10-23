import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from skills.models import Category, Skill, SkillRequest

URL_LIST = reverse("skill-request-list")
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
def moderator(db):
    return User.objects.create_user(
        email="moderator@example.com",
        password=PASSWORD,
        role=User.Role.MODERATOR,
    )


@pytest.fixture
def authed_client(api_client, user):
    api_client.force_authenticate(user=user)
    return api_client


def _create_payload(**overrides):
    data = {
        "title": "Docker",
        "category": "PROGRAMMING",
    }
    data.update(overrides)
    return data


@pytest.mark.django_db
def test_create_skill_request_pending(authed_client, user):
    resp = authed_client.post(URL_LIST, _create_payload(), format="json")
    assert resp.status_code == 201
    assert resp.data["status"] == SkillRequest.Status.PENDING
    assert resp.data["title"] == "Docker"
    assert resp.data["user"] == user.email
    assert SkillRequest.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_create_strips_title(authed_client):
    resp = authed_client.post(
        URL_LIST,
        _create_payload(title="  Kubernetes  "),
        format="json",
    )
    assert resp.status_code == 201
    assert resp.data["title"] == "Kubernetes"


@pytest.mark.django_db
def test_duplicate_pending_title_400(authed_client):
    authed_client.post(URL_LIST, _create_payload(), format="json")
    resp = authed_client.post(URL_LIST, _create_payload(), format="json")
    assert resp.status_code == 400


@pytest.mark.django_db
def test_duplicate_pending_title_case_insensitive_400(authed_client):
    authed_client.post(URL_LIST, _create_payload(title="docker"), format="json")
    resp = authed_client.post(URL_LIST, _create_payload(title="Docker"), format="json")
    assert resp.status_code == 400


@pytest.mark.django_db
def test_create_when_skill_exists_400(authed_client):
    Skill.objects.create(title="Python")
    resp = authed_client.post(
        URL_LIST,
        _create_payload(title="python"),
        format="json",
    )
    assert resp.status_code == 400
    assert SkillRequest.objects.count() == 0


@pytest.mark.django_db
def test_create_same_title_after_reject_ok(authed_client, user):
    SkillRequest.objects.create(
        user=user,
        title="Docker",
        category="PROGRAMMING",
        status=SkillRequest.Status.REJECTED,
    )
    resp = authed_client.post(URL_LIST, _create_payload(title="Docker"), format="json")
    assert resp.status_code == 201
    assert resp.data["status"] == SkillRequest.Status.PENDING


@pytest.mark.django_db
def test_user_cannot_approve_403(authed_client, user):
    skill_request = SkillRequest.objects.create(
        user=user,
        title="Docker",
        category="PROGRAMMING",
    )
    resp = authed_client.post(
        reverse("skill-request-approve", args=[skill_request.pk]),
    )
    assert resp.status_code == 403
    skill_request.refresh_from_db()
    assert skill_request.status == SkillRequest.Status.PENDING
    assert not Skill.objects.filter(title__iexact="Docker").exists()


@pytest.mark.django_db
def test_moderator_approve_creates_skill(api_client, user, moderator):
    skill_request = SkillRequest.objects.create(
        user=user,
        title="Docker",
        category="PROGRAMMING",
    )
    api_client.force_authenticate(user=moderator)
    resp = api_client.post(reverse("skill-request-approve", args=[skill_request.pk]))
    assert resp.status_code == 200

    skill_request.refresh_from_db()
    assert skill_request.status == SkillRequest.Status.APPROVED
    assert skill_request.reviewed_by == moderator
    assert skill_request.reviewed_at is not None
    assert Skill.objects.filter(title="Docker").exists()


@pytest.mark.django_db
def test_second_approve_returns_400(api_client, user, moderator):
    skill_request = SkillRequest.objects.create(
        user=user,
        title="Docker",
        category="PROGRAMMING",
    )
    api_client.force_authenticate(user=moderator)
    url = reverse("skill-request-approve", args=[skill_request.pk])
    assert api_client.post(url).status_code == 200

    resp = api_client.post(url)

    assert resp.status_code == 400
    assert "status" in resp.data
    assert Skill.objects.filter(title__iexact="Docker").count() == 1

    skill_request.refresh_from_db()
    assert skill_request.status == SkillRequest.Status.APPROVED


@pytest.mark.django_db
def test_approve_after_reject_returns_400(api_client, user, moderator):
    skill_request = SkillRequest.objects.create(
        user=user,
        title="Docker",
        category="PROGRAMMING",
        status=SkillRequest.Status.REJECTED,
    )
    api_client.force_authenticate(user=moderator)

    resp = api_client.post(reverse("skill-request-approve", args=[skill_request.pk]))

    assert resp.status_code == 400
    assert "status" in resp.data

    skill_request.refresh_from_db()
    assert skill_request.status == SkillRequest.Status.REJECTED
    assert not Skill.objects.filter(title__iexact="Docker").exists()


@pytest.mark.django_db
def test_reject_after_approve_returns_400(api_client, user, moderator):
    skill_request = SkillRequest.objects.create(
        user=user,
        title="Docker",
        category="PROGRAMMING",
    )
    api_client.force_authenticate(user=moderator)
    approve_url = reverse("skill-request-approve", args=[skill_request.pk])
    assert api_client.post(approve_url).status_code == 200

    resp = api_client.post(reverse("skill-request-reject", args=[skill_request.pk]))

    assert resp.status_code == 400

    skill_request.refresh_from_db()
    assert skill_request.status == SkillRequest.Status.APPROVED
    # Скилл остаётся в каталоге — рассинхрона между статусом и каталогом нет.
    assert Skill.objects.filter(title__iexact="Docker").count() == 1


@pytest.mark.django_db
def test_second_reject_returns_400(api_client, user, moderator):
    skill_request = SkillRequest.objects.create(
        user=user,
        title="Docker",
        category="PROGRAMMING",
    )
    api_client.force_authenticate(user=moderator)
    url = reverse("skill-request-reject", args=[skill_request.pk])
    assert api_client.post(url).status_code == 200

    resp = api_client.post(url)

    assert resp.status_code == 400
    assert "status" in resp.data

    skill_request.refresh_from_db()
    assert skill_request.status == SkillRequest.Status.REJECTED


@pytest.mark.django_db
def test_approve_reuses_existing_skill_case_insensitive(api_client, user, moderator):
    existing = Skill.objects.create(
        title="Python",
    )
    skill_request = SkillRequest.objects.create(
        user=user,
        title="python",
        category="LANGUAGES",
    )
    api_client.force_authenticate(user=moderator)
    resp = api_client.post(reverse("skill-request-approve", args=[skill_request.pk]))
    assert resp.status_code == 200
    assert Skill.objects.filter(title__iexact="Python").count() == 1
    assert Skill.objects.get(title__iexact="python").pk == existing.pk


@pytest.mark.django_db
def test_user_retrieve_foreign_request_404(authed_client, other_user):
    skill_request = SkillRequest.objects.create(
        user=other_user,
        title="Docker",
        category="PROGRAMMING",
    )
    resp = authed_client.get(reverse("skill-request-detail", args=[skill_request.pk]))
    assert resp.status_code == 404


@pytest.mark.django_db
def test_moderator_can_retrieve_foreign_request(api_client, user, moderator):
    skill_request = SkillRequest.objects.create(
        user=user,
        title="Docker",
        category="PROGRAMMING",
    )
    api_client.force_authenticate(user=moderator)
    resp = api_client.get(reverse("skill-request-detail", args=[skill_request.pk]))
    assert resp.status_code == 200
    assert resp.data["id"] == skill_request.pk


@pytest.mark.django_db
def test_list_returns_only_own_even_for_moderator(api_client, user, moderator):
    SkillRequest.objects.create(
        user=user,
        title="Docker",
        category="PROGRAMMING",
    )
    SkillRequest.objects.create(
        user=moderator,
        title="Rust",
        category="PROGRAMMING",
    )
    api_client.force_authenticate(user=moderator)
    resp = api_client.get(URL_LIST)
    assert resp.status_code == 200
    assert resp.data["count"] == 1
    assert resp.data["results"][0]["title"] == "Rust"


@pytest.mark.django_db
def test_list_filter_by_status(authed_client, user):
    SkillRequest.objects.create(
        user=user,
        title="Docker",
        category="PROGRAMMING",
        status=SkillRequest.Status.PENDING,
    )
    SkillRequest.objects.create(
        user=user,
        title="Rust",
        category="PROGRAMMING",
        status=SkillRequest.Status.APPROVED,
    )
    resp = authed_client.get(f"{URL_LIST}?status=PENDING")
    assert resp.status_code == 200
    assert resp.data["count"] == 1
    assert resp.data["results"][0]["title"] == "Docker"


@pytest.mark.django_db
def test_user_cannot_patch_status(authed_client, user):
    skill_request = SkillRequest.objects.create(
        user=user,
        title="Docker",
        category="PROGRAMMING",
    )
    resp = authed_client.patch(
        reverse("skill-request-detail", args=[skill_request.pk]),
        {"status": SkillRequest.Status.APPROVED},
        format="json",
    )
    assert resp.status_code == 405
    skill_request.refresh_from_db()
    assert skill_request.status == SkillRequest.Status.PENDING


@pytest.mark.django_db
def test_moderator_reject_does_not_create_skill(api_client, user, moderator):
    skill_request = SkillRequest.objects.create(
        user=user,
        title="Docker",
        category="PROGRAMMING",
    )
    api_client.force_authenticate(user=moderator)
    resp = api_client.post(reverse("skill-request-reject", args=[skill_request.pk]))
    assert resp.status_code == 200
    skill_request.refresh_from_db()
    assert skill_request.status == SkillRequest.Status.REJECTED
    assert skill_request.reviewed_by == moderator
    assert not Skill.objects.filter(title__iexact="Docker").exists()


@pytest.mark.django_db
def test_list_requires_authentication(api_client):
    resp = api_client.get(URL_LIST)
    assert resp.status_code == 401


@pytest.mark.django_db
def test_moderator_sees_pending_requests_from_different_users(
    api_client,
    user,
    other_user,
    moderator,
):
    SkillRequest.objects.create(
        user=user,
        title="Docker",
        category="PROGRAMMING",
    )
    SkillRequest.objects.create(
        user=other_user,
        title="Rust",
        category="PROGRAMMING",
    )
    SkillRequest.objects.create(
        user=user,
        title="Python",
        category="PROGRAMMING",
        status=SkillRequest.Status.REJECTED,
    )

    api_client.force_authenticate(user=moderator)

    resp = api_client.get(reverse("skill-request-moderation"))

    assert resp.status_code == 200
    assert resp.data["count"] == 2

    titles = {item["title"] for item in resp.data["results"]}
    assert titles == {"Docker", "Rust"}

    emails = {item["user"] for item in resp.data["results"]}
    assert emails == {user.email, other_user.email}


@pytest.mark.django_db
def test_user_cannot_access_moderation_queue(authed_client):
    resp = authed_client.get(reverse("skill-request-moderation"))

    assert resp.status_code == 403


@pytest.mark.django_db
def test_moderator_can_approve_request_from_moderation_queue(
    api_client,
    user,
    moderator,
):
    SkillRequest.objects.create(
        user=user,
        title="Rust",
        category="PROGRAMMING",
    )

    api_client.force_authenticate(user=moderator)

    queue_resp = api_client.get(reverse("skill-request-moderation"))

    assert queue_resp.status_code == 200
    assert queue_resp.data["count"] == 1

    request_id = queue_resp.data["results"][0]["id"]

    approve_resp = api_client.post(
        reverse("skill-request-approve", args=[request_id]),
    )

    assert approve_resp.status_code == 200
    assert Skill.objects.filter(title="Rust").exists()


@pytest.mark.django_db
def test_approved_request_disappears_from_moderation_queue(
    api_client,
    user,
    moderator,
):
    skill_request = SkillRequest.objects.create(
        user=user,
        title="Rust",
        category="PROGRAMMING",
    )

    api_client.force_authenticate(user=moderator)

    queue_url = reverse("skill-request-moderation")

    resp = api_client.get(queue_url)
    assert resp.data["count"] == 1

    approve_resp = api_client.post(
        reverse("skill-request-approve", args=[skill_request.pk]),
    )
    assert approve_resp.status_code == 200

    resp = api_client.get(queue_url)

    assert resp.status_code == 200
    assert resp.data["count"] == 0
    assert resp.data["results"] == []


@pytest.mark.django_db
def test_moderation_queue_filter_by_category(
    api_client,
    user,
    other_user,
    moderator,
):
    SkillRequest.objects.create(
        user=user,
        title="Docker",
        category="PROGRAMMING",
    )
    SkillRequest.objects.create(
        user=other_user,
        title="English",
        category="LANGUAGES",
    )

    api_client.force_authenticate(user=moderator)

    resp = api_client.get(
        reverse("skill-request-moderation"),
        {"category": "PROGRAMMING"},
    )

    assert resp.status_code == 200
    assert resp.data["count"] == 1
    assert resp.data["results"][0]["title"] == "Docker"


@pytest.mark.django_db
def test_approve_cyrillic_categories_get_distinct_slugs(api_client, user, moderator):
    # Кириллица раньше склеивалась: slugify резал не-ASCII, и «Дизайн»
    # с «Математикой» превращались в одну категорию OTHER.
    design = SkillRequest.objects.create(
        user=user,
        title="Figma",
        category="Дизайн",
    )
    math_req = SkillRequest.objects.create(
        user=user,
        title="Теория вероятностей",
        category="Математика",
    )
    api_client.force_authenticate(user=moderator)

    assert (
        api_client.post(reverse("skill-request-approve", args=[design.pk])).status_code
        == 200
    )
    assert (
        api_client.post(
            reverse("skill-request-approve", args=[math_req.pk])
        ).status_code
        == 200
    )

    slugs = set(
        Category.objects.values_list("slug", flat=True).filter(
            slug__in=["ДИЗАЙН", "МАТЕМАТИКА"]
        )
    )
    assert slugs == {"ДИЗАЙН", "МАТЕМАТИКА"}
    assert "ДИЗАЙН" != "МАТЕМАТИКА"

    figma = Skill.objects.get(title="Figma")
    assert list(figma.categories.values_list("slug", flat=True)) == ["ДИЗАЙН"]


@pytest.mark.django_db
def test_approve_latin_category_slug_still_works(api_client, user, moderator):
    skill_request = SkillRequest.objects.create(
        user=user,
        title="Kubernetes",
        category="Web Dev",
    )
    api_client.force_authenticate(user=moderator)

    assert (
        api_client.post(
            reverse("skill-request-approve", args=[skill_request.pk])
        ).status_code
        == 200
    )

    assert Category.objects.filter(slug="WEB-DEV").exists()
