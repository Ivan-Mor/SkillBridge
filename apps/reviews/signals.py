from django.db.models import Avg
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from profiles.models import UserProfile

from .models import Review


def _recalculate_avg_rating(to_user_id):
    avg = Review.objects.filter(to_user_id=to_user_id).aggregate(v=Avg("rating"))["v"]
    UserProfile.objects.filter(user_id=to_user_id).update(avg_rating=avg or 0)


@receiver(post_save, sender=Review)
@receiver(post_delete, sender=Review)
def update_avg_rating(instance, **kwargs):
    """Пересчитать UserProfile.avg_rating получателя отзыва."""
    _recalculate_avg_rating(instance.to_user_id)
