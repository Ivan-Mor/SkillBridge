"""Matching engine: поиск мэтчей для юзера и скоринг.

Алгоритм:
  для юзера A находим кандидатов B, у которых есть TEACH-навыки из A.learn_skills,
  скорим по формуле и возвращаем топ-N.
  Если у A karma_debt > 0 — пустой список (нельзя учиться, пока не отдаст долг).

score = mutual * MUTUAL_WEIGHT + friend_bonus + avg_rating * AVG_RATING_WEIGHT
        + karma_debt * KARMA_DEBT_WEIGHT + level_bonus + activity_bonus
  где:
    mutual       = |B TEACH ∩ A LEARN| + |A TEACH ∩ B LEARN|  (оба направления обмена)
    friend_bonus = FRIEND_BOOST если B — друг A (UserProfile.friends),
                   порядок величины — между mutual и остальными весами:
                   друг обгоняет не-друга с большей rating, но дополнительный
                   mutual-навык всё равно важнее дружбы
    avg_rating   = UserProfile.avg_rating кандидата B (0 если отзывов нет)
    karma_debt   = User.karma_debt кандидата B (бонус тем, кому надо отдать долг)
    level_bonus  = сумма по skills из they_teach_me бонуса/штрафа за разницу уровней
                   ментора и ученика (delta = LEVEL[B] - LEVEL[A]):
                       delta >= +2 → +30   (EXPERT → BEGINNER, отличный ментор)
                       delta == +1 → +20
                       delta ==  0 → +5
                       delta == -1 → -40   (ментор слабее ученика)
                       delta <= -2 → -100  (сильно слабее)
    activity_bonus = +10 если B был онлайн за последние ACTIVITY_HOURS

Кандидаты с score < MIN_MATCH_SCORE отсекаются.
"""

from collections import defaultdict
from datetime import timedelta

from django.utils import timezone

from accounts.models import User
from profiles.models import UserProfile, UserSkill
from skills.models import Skill

LEVEL_VALUES = {
    UserSkill.Level.BEGINNER: 1,
    UserSkill.Level.INTERMEDIATE: 2,
    UserSkill.Level.EXPERT: 3,
}

MUTUAL_WEIGHT = 10000
FRIEND_BOOST = 5000  # между MUTUAL_WEIGHT (10000) и AVG_RATING_WEIGHT (1000)
AVG_RATING_WEIGHT = 1000
KARMA_DEBT_WEIGHT = 100
ACTIVITY_BONUS = 10
ACTIVITY_HOURS = 24
MATCH_LIMIT = 20
MIN_MATCH_SCORE = 0


def _level_delta_score(mentor_level, learner_level):
    """Бонус/штраф за разницу уровней ментора и ученика."""
    delta = LEVEL_VALUES.get(mentor_level, 0) - LEVEL_VALUES.get(learner_level, 0)
    if delta >= 2:
        return 30
    if delta == 1:
        return 20
    if delta == 0:
        return 5
    if delta == -1:
        return -40
    return -100  # delta <= -2


def get_user_skill_sets(user):
    """LEARN ({skill_id: level}) и TEACH (set[skill_id]) навыки user'a.

    LEARN — dict по skill_id (защита от гипотетических дублей: даже если в БД
    окажется два UserSkill(A, LEARN, Python), уровень возьмётся один).
    """
    learn = {}
    for us in UserSkill.objects.filter(user=user, type=UserSkill.Type.LEARN):
        learn[us.skill_id] = us.level
    teach = set(
        UserSkill.objects.filter(user=user, type=UserSkill.Type.TEACH).values_list(
            "skill_id", flat=True
        )
    )
    return learn, teach


def find_teachers(learn_skill_ids, exclude_user):
    """Кандидаты B (≠ exclude_user) с TEACH ∈ learn_skill_ids.

    Возвращает {candidate_id: {skill_id: level}} — dict по skill_id внутри
    каждого кандидата (защита от дублей: дублирующий UserSkill не раздует score).
    """
    teachers = defaultdict(dict)
    for us in UserSkill.objects.filter(
        type=UserSkill.Type.TEACH, skill_id__in=learn_skill_ids
    ).exclude(user=exclude_user):
        teachers[us.user_id][us.skill_id] = us.level
    return teachers


def find_students(teach_skill_ids, exclude_user):
    """Кандидаты B с LEARN ∈ teach_skill_ids (кого A может научить).

    Возвращает {candidate_id: set[skill_id]}.
    """
    students = defaultdict(set)
    if not teach_skill_ids:
        return students
    for us in UserSkill.objects.filter(
        type=UserSkill.Type.LEARN, skill_id__in=teach_skill_ids
    ).exclude(user=exclude_user):
        students[us.user_id].add(us.skill_id)
    return students


def calculate_match_score(
    they_teach_me, i_teach_them, learn_levels, candidate, now, friend_profile_ids
):
    """Score для одного кандидата по формуле из модуля docstring."""
    mutual = len(they_teach_me) + len(i_teach_them)

    friend_bonus = FRIEND_BOOST if candidate.profile.pk in friend_profile_ids else 0

    level_bonus = 0
    for skill_id, mentor_level in they_teach_me.items():
        learner_level = learn_levels.get(skill_id)
        if learner_level is None:
            continue  # A не LEARN этот skill (защита, по факту невозможно)
        level_bonus += _level_delta_score(mentor_level, learner_level)

    activity_bonus = (
        ACTIVITY_BONUS
        if candidate.last_seen
        and candidate.last_seen >= now - timedelta(hours=ACTIVITY_HOURS)
        else 0
    )

    try:
        avg_rating = float(candidate.profile.avg_rating)
    except UserProfile.DoesNotExist:
        avg_rating = 0
    return (
        mutual * MUTUAL_WEIGHT
        + friend_bonus
        + avg_rating * AVG_RATING_WEIGHT
        + candidate.karma_debt * KARMA_DEBT_WEIGHT
        + level_bonus
        + activity_bonus
    )


def build_match(candidate, they_teach_me, i_teach_them, skills_map, score, is_friend):
    """Построить dict ответа для одного мэтча."""
    return {
        "user": {"id": candidate.pk, "email": candidate.email},
        "score": score,
        "mutual": len(they_teach_me) + len(i_teach_them),
        "is_friend": is_friend,
        "they_teach_me": [
            skills_map[sid] for sid in they_teach_me if sid in skills_map
        ],
        "i_teach_them": [skills_map[sid] for sid in i_teach_them if sid in skills_map],
    }


def get_matches_for_user(user):
    """Оркестрация: найти мэтчи для user, отсортировать по score desc, топ-N."""
    if user.karma_debt > 0:
        return []  # должен сначала отдать долг менторством

    learn_levels, teach_ids = get_user_skill_sets(user)
    if not learn_levels:
        return []

    teachers = find_teachers(learn_levels.keys(), user)
    if not teachers:
        return []

    students = find_students(teach_ids, user)

    # Друзья user'a (один запрос; сравнение по pk профиля кандидата).
    friend_profile_ids = set(user.profile.friends.values_list("pk", flat=True))

    candidates = {
        u.pk: u
        for u in User.objects.filter(
            pk__in=teachers.keys(), is_active=True, is_blocked=False
        ).select_related("profile")
    }

    relevant_skill_ids = set()
    for pairs in teachers.values():
        relevant_skill_ids.update(pairs.keys())
    for sids in students.values():
        relevant_skill_ids.update(sids)
    skills_map = {
        s.pk: {
            "id": s.pk,
            "title": s.title,
            "categories": [c.slug for c in s.categories.all()],
        }
        for s in Skill.objects.filter(pk__in=relevant_skill_ids).prefetch_related(
            "categories"
        )
    }

    now = timezone.now()
    matches = []
    for cand_id, they_teach_me in teachers.items():
        candidate = candidates.get(cand_id)
        if candidate is None:
            continue  # неактивный/заблокирован
        i_teach_them = students.get(cand_id, set())
        is_friend = candidate.profile.pk in friend_profile_ids
        score = calculate_match_score(
            they_teach_me,
            i_teach_them,
            learn_levels,
            candidate,
            now,
            friend_profile_ids,
        )
        if score < MIN_MATCH_SCORE:
            continue  # совсем слабый мэтч — не показываем
        matches.append(
            build_match(
                candidate, they_teach_me, i_teach_them, skills_map, score, is_friend
            )
        )

    matches.sort(key=lambda m: m["score"], reverse=True)
    return matches[:MATCH_LIMIT]
