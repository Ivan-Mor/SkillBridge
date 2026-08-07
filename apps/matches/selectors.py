"""Matching engine: поиск мэтчей для юзера и скоринг.

Алгоритм (MVP, без Reviews/Karma):
  для юзера A находим кандидатов B, у которых есть TEACH-навыки из A.learn_skills,
  скорим по формуле и возвращаем топ-N.

score = mutual * MUTUAL_WEIGHT + mentor_level * MENTOR_LEVEL_WEIGHT + activity_bonus
  где:
    mutual        = |B TEACH ∩ A LEARN| + |A TEACH ∩ B LEARN|  (оба направления обмена)
    mentor_level  = максимальный уровень B среди навыков, которым он может научить A
    activity_bonus = +10 если B был онлайн за последние ACTIVITY_HOURS

AvgRating (из ТЗ) пока 0 — нет Reviews. Раскомментировать вес после Task «Reviews».
"""

from collections import defaultdict
from datetime import timedelta

from django.utils import timezone

from accounts.models import User
from profiles.models import UserSkill
from skills.models import Skill

LEVEL_WEIGHTS = {
    UserSkill.Level.BEGINNER: 1,
    UserSkill.Level.INTERMEDIATE: 2,
    UserSkill.Level.EXPERT: 3,
}

MUTUAL_WEIGHT = 10000
MENTOR_LEVEL_WEIGHT = 100
# AVG_RATING_WEIGHT = 1000  # после Reviews: avg_rating(B) * 1000
ACTIVITY_BONUS = 10
ACTIVITY_HOURS = 24
MATCH_LIMIT = 20


def get_matches_for_user(user):
    """Возвращает список мэтчей (dict) для user, отсортированных по score desc."""
    learn_skill_ids = set(
        UserSkill.objects.filter(user=user, type=UserSkill.Type.LEARN)
        .values_list("skill_id", flat=True)
    )
    if not learn_skill_ids:
        return []  # A ничего не хочет учить → мэтчить нечего

    teach_skill_ids = set(
        UserSkill.objects.filter(user=user, type=UserSkill.Type.TEACH)
        .values_list("skill_id", flat=True)
    )

    # B TEACH ∩ A LEARN → они могут научить A (they_teach_me).
    they_teach_me = defaultdict(list)  # {candidate_id: [(skill_id, level)]}
    for us in (
        UserSkill.objects.filter(
            type=UserSkill.Type.TEACH, skill_id__in=learn_skill_ids
        )
        .exclude(user=user)
        .select_related("user")
    ):
        they_teach_me[us.user_id].append((us.skill_id, us.level))

    if not they_teach_me:
        return []

    # A TEACH ∩ B LEARN → A может научить B (i_teach_them).
    i_teach_them = defaultdict(list)  # {candidate_id: [skill_id]}
    if teach_skill_ids:
        for us in UserSkill.objects.filter(
            type=UserSkill.Type.LEARN, skill_id__in=teach_skill_ids
        ).exclude(user=user):
            i_teach_them[us.user_id].append(us.skill_id)

    # Отсечь неактивных/заблокированных.
    candidate_ids = list(they_teach_me.keys())
    candidates = {
        u.pk: u
        for u in User.objects.filter(
            pk__in=candidate_ids, is_active=True, is_blocked=False
        )
    }

    # Skill-meta для display (id → {title, category}).
    relevant_skill_ids = {sid for pairs in they_teach_me.values() for sid, _ in pairs}
    relevant_skill_ids.update(
        sid for sids in i_teach_them.values() for sid in sids
    )
    skills_map = {
        s.pk: {"id": s.pk, "title": s.title, "category": s.category}
        for s in Skill.objects.filter(pk__in=relevant_skill_ids)
    }

    now = timezone.now()
    activity_threshold = now - timedelta(hours=ACTIVITY_HOURS)

    matches = []
    for cand_id, teach_pairs in they_teach_me.items():
        candidate = candidates.get(cand_id)
        if candidate is None:
            continue  # неактивный или заблокирован — пропускаем

        they_teach_me_skills = [
            skills_map[sid] for sid, _ in teach_pairs if sid in skills_map
        ]
        learn_from_me_ids = i_teach_them.get(cand_id, [])
        i_teach_them_skills = [
            skills_map[sid] for sid in learn_from_me_ids if sid in skills_map
        ]

        mutual = len(teach_pairs) + len(learn_from_me_ids)
        mentor_level = max(
            (LEVEL_WEIGHTS.get(level, 0) for _, level in teach_pairs),
            default=0,
        )
        activity_bonus = (
            ACTIVITY_BONUS
            if candidate.last_seen and candidate.last_seen >= activity_threshold
            else 0
        )
        score = (
            mutual * MUTUAL_WEIGHT
            + mentor_level * MENTOR_LEVEL_WEIGHT
            + activity_bonus
        )

        matches.append(
            {
                "user": {"id": candidate.pk, "email": candidate.email},
                "score": score,
                "mutual": mutual,
                "they_teach_me": they_teach_me_skills,
                "i_teach_them": i_teach_them_skills,
            }
        )

    matches.sort(key=lambda m: m["score"], reverse=True)
    return matches[:MATCH_LIMIT]
