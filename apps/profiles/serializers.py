from rest_framework import serializers

from .models import UserProfile


class UserProfileSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = UserProfile
        fields = ["id", "email", "avatar", "avatar_url", "bio", "country", "friends"]
        read_only_fields = ["id", "email", "avatar_url", "friends"]

    def get_avatar_url(self, obj):
        if obj.avatar:
            return obj.avatar.url
        return None
