from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from certificates.models import Certificate

from .models import FriendRequest, UserProfile, UserSkill


class ProfileCertificateSerializer(serializers.ModelSerializer):
    """Verified-сертификат в блоке профиля (подтверждение компетенции)."""

    skill_title = serializers.CharField(source="skill.title", read_only=True)

    class Meta:
        model = Certificate
        fields = ("id", "skill_title", "verified_at", "file")
        read_only_fields = fields


class UserProfileSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    avatar_url = serializers.SerializerMethodField()
    certificates = serializers.SerializerMethodField()

    class Meta:
        model = UserProfile
        fields = [
            "id",
            "email",
            "avatar",
            "avatar_url",
            "bio",
            "country",
            "friends",
            "avg_rating",
            "reviews_count",
            "certificates",
        ]
        read_only_fields = [
            "id",
            "email",
            "avatar_url",
            "friends",
            "avg_rating",
            "reviews_count",
        ]

    def get_avatar_url(self, obj) -> str | None:
        if obj.avatar:
            return obj.avatar.url
        return None

    def get_certificates(self, obj) -> list:
        # Viewset префетчит только verified в to_attr='verified_certificates';
        # без префетча (например, /api/auth/me/) — прямой запрос, чтобы
        # неверифицированные не попали в выдачу.
        verified = getattr(obj, "verified_certificates", None)
        if verified is None:
            verified = obj.user.certificates.filter(is_verified=True)

        return ProfileCertificateSerializer(verified, many=True).data


class FriendSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(
        source="user.email",
        read_only=True,
    )
    avatar_url = serializers.SerializerMethodField()
    is_online = serializers.SerializerMethodField()

    class Meta:
        model = UserProfile
        fields = (
            "id",
            "email",
            "avatar_url",
            "avg_rating",
            "is_online",
        )
        read_only_fields = fields

    def get_avatar_url(self, obj) -> str | None:
        if not obj.avatar:
            return None

        return obj.avatar.url

    def get_is_online(self, obj) -> bool:
        if obj.user.last_seen is None:
            return False

        return timezone.now() - obj.user.last_seen <= timedelta(minutes=5)


class FriendRequestSerializer(serializers.ModelSerializer):
    from_user = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = FriendRequest
        fields = (
            "id",
            "from_user",
            "to_user",
            "status",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "from_user",
            "status",
            "created_at",
            "updated_at",
        )

    def validate(self, attrs):
        request = self.context["request"]
        from_user = request.user
        to_user = attrs["to_user"]

        if from_user == to_user:
            raise serializers.ValidationError(
                {"to_user": "Нельзя отправить заявку самому себе."}
            )

        if to_user.is_blocked:
            raise serializers.ValidationError(
                {"to_user": "Нельзя отправить заявку заблокированному пользователю."}
            )

        if UserProfile.objects.filter(user=from_user, friends__user=to_user).exists():
            raise serializers.ValidationError(
                {"to_user": "Пользователь уже у вас в друзьях."}
            )

        if FriendRequest.objects.filter(
            from_user=from_user,
            to_user=to_user,
            status=FriendRequest.Status.PENDING,
        ).exists():
            raise serializers.ValidationError(
                {"to_user": "Заявка этому пользователю уже отправлена."}
            )

        return attrs


class UserSkillSerializer(serializers.ModelSerializer):
    """Навык пользователя. skill — writable (pk), skill_title — для display."""

    skill_title = serializers.CharField(source="skill.title", read_only=True)
    skill_categories = serializers.SlugRelatedField(
        source="skill.categories",
        slug_field="slug",
        many=True,
        read_only=True,
    )

    class Meta:
        model = UserSkill
        fields = (
            "id",
            "skill",
            "type",
            "level",
            "skill_title",
            "skill_categories",
            "created_at",
        )
        read_only_fields = ("id", "skill_title", "skill_categories", "created_at")

    def validate(self, attrs):
        # UniqueConstraint(user, skill, type) НЕ валидируется DRF автоматически
        # (составной unique + user подставляется в perform_create, не от клиента).
        # Проверяем явно при create — иначе дубликат дойдёт до БД → IntegrityError.
        if self.instance is None:
            request = self.context["request"]
            if UserSkill.objects.filter(
                user=request.user, skill=attrs["skill"], type=attrs["type"]
            ).exists():
                raise serializers.ValidationError(
                    {"skill": "Этот навык уже добавлен с таким типом."}
                )
        return attrs
