from rest_framework import serializers

from .models import Skill


class SkillSerializer(serializers.ModelSerializer):
    """Справочник навыков — только для чтения."""

    class Meta:
        model = Skill
        fields = ("id", "title", "category", "description", "created_at")
        read_only_fields = fields
