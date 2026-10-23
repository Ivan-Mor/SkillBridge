from rest_framework import serializers


class SkillBriefSerializer(serializers.Serializer):
    """Краткое представление навыка в выдаче мэтчей."""

    id = serializers.IntegerField(read_only=True)
    title = serializers.CharField(read_only=True)
    categories = serializers.ListField(child=serializers.CharField(), read_only=True)


class UserBriefSerializer(serializers.Serializer):
    """Краткое представление юзера (без профиля/пароля)."""

    id = serializers.IntegerField(read_only=True)
    email = serializers.EmailField(read_only=True)


class MatchSerializer(serializers.Serializer):
    """Один мэтч — результат selectors.get_matches_for_user (dict, не модель)."""

    user = UserBriefSerializer(read_only=True)
    score = serializers.IntegerField(read_only=True)
    mutual = serializers.IntegerField(read_only=True)
    is_friend = serializers.BooleanField(read_only=True)
    they_teach_me = SkillBriefSerializer(many=True, read_only=True)
    i_teach_them = SkillBriefSerializer(many=True, read_only=True)
