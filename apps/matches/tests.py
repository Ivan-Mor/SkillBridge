from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from matches.cache_keys import (
    bump_matches_generation,
    get_matches_generation,
    matches_cache_key,
)
from matches.constants import MATCHES_GEN_KEY
from matches.selectors import _level_delta_score, get_matches_for_user
from profiles.models import UserSkill
from reviews.models import Review
from session_logs.models import SessionLog
from skills.models import Skill

User = get_user_model()

URL = "/api/matches/"
PASS = "Pass1234!"


def _make_user(email):
    u = User.objects.create_user(email=email, password=PASS)
    u.is_active = True
    u.save()
    return u


def _add_us(user, skill, type_, level=UserSkill.Level.INTERMEDIATE):
    return UserSkill.objects.create(user=user, skill=skill, type=type_, level=level)


@pytest.fixture(autouse=True)
def _isolate_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return _make_user("u@x.com")


@pytest.fixture
def authed_client(api_client, user):
    api_client.force_authenticate(user=user)
    return api_client


@pytest.fixture
def skill_python(db):
    return Skill.objects.create(title="Python")


# --- _level_delta_score (unit, table) ---


@pytest.mark.parametrize(
    "mentor,learner,expected",
    [
        (UserSkill.Level.EXPERT, UserSkill.Level.BEGINNER, 30),  # delta +2
        (UserSkill.Level.EXPERT, UserSkill.Level.INTERMEDIATE, 20),  # +1
        (UserSkill.Level.INTERMEDIATE, UserSkill.Level.BEGINNER, 20),  # +1
        (UserSkill.Level.INTERMEDIATE, UserSkill.Level.INTERMEDIATE, 5),  # 0
        (UserSkill.Level.BEGINNER, UserSkill.Level.INTERMEDIATE, -40),  # -1
        (UserSkill.Level.BEGINNER, UserSkill.Level.EXPERT, -100),  # -2
    ],
)
def test_level_delta_score_table(mentor, learner, expected):
    assert _level_delta_score(mentor, learner) == expected


# --- get_matches_for_user (selector) ---


@pytest.mark.django_db
def test_no_learn_skills_returns_empty(user, skill_python):
    # A только TEACH → мэтчить нечего.
    _add_us(user, skill_python, UserSkill.Type.TEACH)
    assert get_matches_for_user(user) == []


@pytest.mark.django_db
def test_single_direction_match(user, skill_python):
    b = _make_user("b@x.com")
    _add_us(user, skill_python, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)
    _add_us(b, skill_python, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)

    matches = get_matches_for_user(user)
    assert len(matches) == 1
    m = matches[0]
    assert m["user"]["email"] == "b@x.com"
    assert m["mutual"] == 1  # только they_teach_me
    assert len(m["they_teach_me"]) == 1
    assert m["i_teach_them"] == []


@pytest.mark.django_db
def test_mutual_match_both_directions(user, skill_python):
    # A: LEARN Python + TEACH Guitar; B: TEACH Python + LEARN Guitar → mutual=2.
    b = _make_user("b@x.com")
    guitar = Skill.objects.create(title="Guitar")
    _add_us(user, skill_python, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)
    _add_us(user, guitar, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)
    _add_us(b, skill_python, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)
    _add_us(b, guitar, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)

    matches = get_matches_for_user(user)
    m = matches[0]
    assert m["mutual"] == 2
    assert len(m["they_teach_me"]) == 1
    assert len(m["i_teach_them"]) == 1


@pytest.mark.django_db
def test_blocked_candidate_excluded(user, skill_python):
    b = _make_user("b@x.com")
    b.is_blocked = True
    b.save()
    _add_us(user, skill_python, UserSkill.Type.LEARN)
    _add_us(b, skill_python, UserSkill.Type.TEACH)
    assert get_matches_for_user(user) == []


@pytest.mark.django_db
def test_inactive_candidate_excluded(user, skill_python):
    b = _make_user("b@x.com")
    b.is_active = False
    b.save()
    _add_us(user, skill_python, UserSkill.Type.LEARN)
    _add_us(b, skill_python, UserSkill.Type.TEACH)
    assert get_matches_for_user(user) == []


@pytest.mark.django_db
def test_scoring_level_delta_bonus(user, skill_python):
    # delta +2 (EXPERT vs BEGINNER) → level_bonus +30.
    # score = 1*10000 + 30 + 0(activity None) = 10030.
    b = _make_user("b@x.com")
    _add_us(user, skill_python, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)
    _add_us(b, skill_python, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)

    matches = get_matches_for_user(user)
    assert matches[0]["score"] == 10030


@pytest.mark.django_db
def test_scoring_includes_avg_rating(user, skill_python):
    # score = 1*10000 + 4.5*1000 + 30 + 0 = 14530.
    b = _make_user("b@x.com")
    b.profile.avg_rating = Decimal("4.50")
    b.profile.save(update_fields=["avg_rating"])
    _add_us(user, skill_python, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)
    _add_us(b, skill_python, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)

    matches = get_matches_for_user(user)
    assert matches[0]["score"] == 14530


@pytest.mark.django_db
def test_scoring_includes_karma_debt(user, skill_python):
    # score = 1*10000 + 0*1000 + 1*100 + 30 + 0 = 10130.
    b = _make_user("b@x.com")
    b.karma_debt = 1
    b.save(update_fields=["karma_debt"])
    _add_us(user, skill_python, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)
    _add_us(b, skill_python, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)

    matches = get_matches_for_user(user)
    assert matches[0]["score"] == 10130


@pytest.mark.django_db
def test_learner_with_karma_debt_gets_no_matches(user, skill_python):
    user.karma_debt = 1
    user.save(update_fields=["karma_debt"])
    b = _make_user("b@x.com")
    _add_us(user, skill_python, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)
    _add_us(b, skill_python, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)
    assert get_matches_for_user(user) == []


# --- API + кэш ---


@pytest.mark.django_db
def test_matches_api_requires_auth(api_client):
    assert api_client.get(URL).status_code == 401


@pytest.mark.django_db
def test_matches_api_returns_list(authed_client):
    resp = authed_client.get(URL)
    assert resp.status_code == 200
    assert isinstance(resp.data, list)


@pytest.mark.django_db
def test_matches_api_caches_result(authed_client, user, skill_python):
    # Первый запрос → selector дёргается; второй → из кэша, selector НЕ дёргается.
    b = _make_user("b@x.com")
    _add_us(user, skill_python, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)
    _add_us(b, skill_python, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)

    with patch("matches.views.get_matches_for_user") as mock_sel:
        mock_sel.return_value = [
            {
                "user": {"id": 1, "email": "b@x.com"},
                "score": 100,
                "mutual": 1,
                "they_teach_me": [],
                "i_teach_them": [],
            }
        ]
        authed_client.get(URL)
        assert mock_sel.call_count == 1
        authed_client.get(URL)  # из кэша
        assert mock_sel.call_count == 1  # не вырос → кэш сработал


@pytest.mark.django_db
def test_cache_invalidated_on_userskill_change(authed_client, user, skill_python):
    # Signal post_save на UserSkill должен сбросить кэш user'а.
    b = _make_user("b@x.com")
    _add_us(user, skill_python, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)
    _add_us(b, skill_python, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)

    authed_client.get(URL)  # prime cache
    key = matches_cache_key(user.pk)
    assert cache.get(key) is not None

    # Любое изменение UserSkill user'а → signal → cache.delete.
    _add_us(user, skill_python, UserSkill.Type.TEACH)
    assert cache.get(key) is None


def test_bump_matches_generation_add_then_incr():
    # Нет ключа → add ставит 1; повтор → incr. Без django_db: только кэш.
    assert get_matches_generation() == 0
    bump_matches_generation()
    assert get_matches_generation() == 1
    bump_matches_generation()
    assert get_matches_generation() == 2


def test_matches_generation_coerces_to_int():
    cache.set(MATCHES_GEN_KEY, "3", timeout=None)
    assert get_matches_generation() == 3
    assert matches_cache_key(42) == "matches:v1:g3:user:42"


@pytest.mark.django_db(transaction=True)
def test_cache_invalidated_on_review(authed_client, user, skill_python):
    # Отзыв о B меняет avg_rating B; кэш A живёт до 15 мин, пока не сменится gen.
    # transaction=True: on_commit реально стреляет (TestCase откатывает транзакцию).
    b = _make_user("b@x.com")
    _add_us(user, skill_python, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)
    _add_us(b, skill_python, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)

    resp = authed_client.get(URL)
    assert resp.status_code == 200
    assert resp.data[0]["score"] == 10030  # рейтинга ещё нет
    old_gen = get_matches_generation()
    old_key = matches_cache_key(user.pk)
    assert cache.get(old_key) is not None

    session = SessionLog.objects.create(
        mentor=b,
        student=user,
        skill=skill_python,
        offered_by=user,
        status=SessionLog.Status.RATING_PENDING,
    )
    Review.objects.create(from_user=user, to_user=b, session=session, rating=5)

    assert get_matches_generation() == old_gen + 1
    # Старый ключ догорает TTL; GET идёт в g{new} и пересчитывает с avg_rating=5.
    resp = authed_client.get(URL)
    assert resp.data[0]["score"] == 15030  # 1*10000 + 5*1000 + 30


# --- FRIEND_BOOST: приоритет друзей (6.7) ---


def _make_friends(u1, u2):
    # Дружба в приложении всегда пишется в обе стороны.
    u1.profile.friends.add(u2.profile)
    u2.profile.friends.add(u1.profile)


@pytest.mark.django_db
def test_scoring_includes_friend_boost(user, skill_python):
    # score = 1*10000 + 5000 (друг) + 0*1000 + 0*100 + 30 + 0 = 15030.
    b = _make_user("b@x.com")
    _make_friends(user, b)
    _add_us(user, skill_python, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)
    _add_us(b, skill_python, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)

    matches = get_matches_for_user(user)
    assert matches[0]["score"] == 15030
    assert matches[0]["is_friend"] is True


@pytest.mark.django_db
def test_friend_ranks_above_non_friend(user, skill_python):
    # Оба кандидата одинаковые, но B — друг: FRIEND_BOOST поднимает его.
    b_friend = _make_user("friend@x.com")
    c_stranger = _make_user("stranger@x.com")
    _make_friends(user, b_friend)
    _add_us(user, skill_python, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)
    for candidate in (b_friend, c_stranger):
        _add_us(candidate, skill_python, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)

    matches = get_matches_for_user(user)
    assert len(matches) == 2
    assert matches[0]["user"]["email"] == "friend@x.com"
    assert matches[0]["is_friend"] is True
    assert matches[0]["score"] == matches[1]["score"] + 5000
    assert matches[1]["user"]["email"] == "stranger@x.com"
    assert matches[1]["is_friend"] is False


@pytest.mark.django_db
def test_karma_debt_blocks_matches_even_with_friends(user, skill_python):
    # Карма-блок приоритетнее дружбы: долг → вообще без мэтчей.
    b = _make_user("b@x.com")
    _make_friends(user, b)
    user.karma_debt = 1
    user.save(update_fields=["karma_debt"])
    _add_us(user, skill_python, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)
    _add_us(b, skill_python, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)

    assert get_matches_for_user(user) == []


@pytest.mark.django_db(transaction=True)
def test_cache_bumps_on_friendship_change(authed_client, user, skill_python):
    # Изменение дружбы должно менять поколение кэша (как Review).
    # transaction=True: on_commit реально стреляет.
    b = _make_user("b@x.com")
    _add_us(user, skill_python, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)
    _add_us(b, skill_python, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)

    resp = authed_client.get(URL)
    assert resp.status_code == 200
    assert resp.data[0]["score"] == 10030  # ещё не друзья

    old_gen = get_matches_generation()
    old_key = matches_cache_key(user.pk)
    assert cache.get(old_key) is not None

    _make_friends(user, b)

    # Дружба = два .add() → два бампа; важно, что поколение выросло.
    assert get_matches_generation() > old_gen
    # GET идёт в g{new} и пересчитывает с FRIEND_BOOST.
    resp = authed_client.get(URL)
    assert resp.data[0]["score"] == 15030  # 1*10000 + 5000 + 30
    assert resp.data[0]["is_friend"] is True


@pytest.mark.django_db(transaction=True)
def test_cache_bumps_on_unfriend(authed_client, user, skill_python):
    b = _make_user("b@x.com")
    _make_friends(user, b)
    _add_us(user, skill_python, UserSkill.Type.LEARN, UserSkill.Level.BEGINNER)
    _add_us(b, skill_python, UserSkill.Type.TEACH, UserSkill.Level.EXPERT)

    resp = authed_client.get(URL)
    assert resp.data[0]["score"] == 15030

    old_gen = get_matches_generation()
    user.profile.friends.remove(b.profile)
    b.profile.friends.remove(user.profile)

    # Два .remove() → два бампа; важно, что поколение выросло.
    assert get_matches_generation() > old_gen
    resp = authed_client.get(URL)
    assert resp.data[0]["score"] == 10030
    assert resp.data[0]["is_friend"] is False


@pytest.mark.django_db
def test_matches_api_creates_notification_for_new_match(
    authed_client,
    user,
    skill_python,
):
    from notifications.models import Notification

    # Первый кандидат.
    first_candidate = _make_user("first@x.com")

    _add_us(user, skill_python, UserSkill.Type.LEARN)
    _add_us(first_candidate, skill_python, UserSkill.Type.TEACH)

    # Первый GET сохраняет снимок, но не создаёт уведомлений.
    response = authed_client.get(URL)

    assert response.status_code == 200
    assert len(response.data) == 1
    assert not Notification.objects.filter(
        recipient=user,
        type=Notification.Type.NEW_MATCH,
    ).exists()

    # Добавляем новый навык пользователю и второго кандидата.
    skill_django = Skill.objects.create(title="Django")

    _add_us(user, skill_django, UserSkill.Type.LEARN)
    second_candidate = _make_user("second@x.com")
    _add_us(second_candidate, skill_django, UserSkill.Type.TEACH)

    # Второй GET обнаруживает нового кандидата.
    response = authed_client.get(URL)

    assert response.status_code == 200
    assert len(response.data) == 2

    notification = Notification.objects.get(
        recipient=user,
        type=Notification.Type.NEW_MATCH,
    )

    assert notification.payload == {
        "candidate_id": second_candidate.id,
    }

    # Повторный GET не должен создавать дубликат.
    response = authed_client.get(URL)

    assert response.status_code == 200
    assert (
        Notification.objects.filter(
            recipient=user,
            type=Notification.Type.NEW_MATCH,
        ).count()
        == 1
    )
