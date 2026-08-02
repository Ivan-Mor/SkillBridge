from django.core.cache import cache

from .models import Skill


def get_all_skills():
    cache_key = "skills:all"

    skills = cache.get(cache_key)

    if skills is None:
        skills = list(
            Skill.objects.all().values(
                "id",
                "title",
                "category",
            )
        )
        cache.set(cache_key, skills, timeout=60 * 60)

    return skills


def invalidate_skills_cache():
    cache.delete("skills:all")
