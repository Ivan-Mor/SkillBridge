from django.db.models.signals import post_save
from django.dispatch import receiver

from accounts.models import User
from profiles.models import UserProfile


@receiver(post_save, sender=User)
def create_profile_for_new_user(sender, instance, created, **kwargs):
    if created and not hasattr(instance, "profile"):
        UserProfile.objects.create(user=instance)
