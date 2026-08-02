from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Skill
from .services import invalidate_skills_cache


@receiver(post_save, sender=Skill)
def clear_cache_after_save(sender, **kwargs):
    """Очищаем кэш после создания или изменения Skill."""
    invalidate_skills_cache()


@receiver(post_delete, sender=Skill)
def clear_cache_after_delete(sender, **kwargs):
    """Очищаем кэш после удаления Skill."""
    invalidate_skills_cache()
