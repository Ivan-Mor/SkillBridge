from django.db.models import Avg, Count
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from profiles.models import UserProfile

from .models import Review


def _recalculate_rating_stats(to_user_id):
    # Лочим строку профиля: два конкурентных отзыва одному получателю без
    # лока каждый посчитает Avg без чужой (незакоммиченной) строки и
    # перезапишет статистику — итог навсегда устареет. Сигнал выполняется
    # в транзакции save()/delete(), лок держится до коммита.
    profile = UserProfile.objects.select_for_update().filter(user_id=to_user_id).first()
    if profile is None:
        return

    agg = Review.objects.filter(to_user_id=to_user_id).aggregate(
        v=Avg("rating"), n=Count("id")
    )
    profile.avg_rating = agg["v"] or 0
    profile.reviews_count = agg["n"] or 0
    profile.save(update_fields=["avg_rating", "reviews_count"])


@receiver(post_save, sender=Review)
@receiver(post_delete, sender=Review)
def update_avg_rating(instance, **kwargs):
    """Пересчитать UserProfile.avg_rating и reviews_count получателя."""
    _recalculate_rating_stats(instance.to_user_id)
