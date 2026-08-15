from django.db.models import Avg, Count
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from profiles.models import UserProfile

from .models import Review


def _recalculate_rating_stats(to_user_id):
    agg = Review.objects.filter(to_user_id=to_user_id).aggregate(
        v=Avg("rating"), n=Count("id")
    )
    UserProfile.objects.filter(user_id=to_user_id).update(
        avg_rating=agg["v"] or 0,
        reviews_count=agg["n"] or 0,
    )


@receiver(post_save, sender=Review)
@receiver(post_delete, sender=Review)
def update_avg_rating(instance, **kwargs):
    """Пересчитать UserProfile.avg_rating и reviews_count получателя."""
    _recalculate_rating_stats(instance.to_user_id)
