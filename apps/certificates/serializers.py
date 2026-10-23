from PIL import Image
from rest_framework import serializers

from .models import Certificate

MAX_FILE_SIZE_MB = 5
MAX_IMAGE_PIXELS = 20_000_000  # 20 Мп — с запасом ниже Pillow-лимита бомбы


class SafeImageField(serializers.ImageField):
    """ImageField, не роняющий запрос 500 на экзотике Pillow
    (декомпрессионная бомба, битый заголовок) — вместо этого 400."""

    def run_validation(self, data):
        try:
            return super().run_validation(data)
        except serializers.ValidationError:
            raise
        except Exception as error:
            raise serializers.ValidationError(
                "Не удалось обработать изображение: файл повреждён или слишком велик."
            ) from error


class CertificateSerializer(serializers.ModelSerializer):
    user = serializers.EmailField(
        source="user.email",
        read_only=True,
    )

    skill_title = serializers.CharField(
        source="skill.title",
        read_only=True,
    )

    skill_categories = serializers.SlugRelatedField(
        source="skill.categories",
        slug_field="slug",
        many=True,
        read_only=True,
    )

    file = SafeImageField()

    class Meta:
        model = Certificate

        fields = [
            "id",
            "user",
            "skill",
            "skill_title",
            "skill_categories",
            "file",
            "is_verified",
            "verified_at",
            "created_at",
        ]

        read_only_fields = [
            "id",
            "user",
            "is_verified",
            "verified_at",
            "created_at",
            "skill_title",
            "skill_categories",
        ]

    def validate_file(self, file):
        # Проверка до сохранения: иначе гигантский файл уедет в S3,
        # а пиксельная бомба уронит запрос при обработке.
        if file.size > MAX_FILE_SIZE_MB * 1024 * 1024:
            raise serializers.ValidationError(f"Файл больше {MAX_FILE_SIZE_MB} МБ.")

        try:
            with Image.open(file) as img:
                if img.width * img.height > MAX_IMAGE_PIXELS:
                    raise serializers.ValidationError(
                        "Изображение слишком большого разрешения."
                    )
        except serializers.ValidationError:
            raise
        except Exception as error:
            raise serializers.ValidationError(
                "Не удалось прочитать изображение."
            ) from error
        finally:
            file.seek(0)

        return file

    def validate(self, attrs):
        instance = self.instance

        if instance and instance.is_verified:
            raise serializers.ValidationError(
                "Подтверждённый сертификат нельзя изменять."
            )

        # Дубликат (user, skill): на create constraint недостижим для
        # авто-валидатора DRF (user read-only), без проверки — IntegrityError.
        skill = (
            attrs.get("skill")
            if instance is None
            else attrs.get("skill", instance.skill)
        )
        if skill is not None:
            duplicates = Certificate.objects.filter(
                user=self.context["request"].user,
                skill=skill,
            )
            if instance is not None:
                duplicates = duplicates.exclude(pk=instance.pk)
            if duplicates.exists():
                raise serializers.ValidationError(
                    {"skill": ("У вас уже есть сертификат для этого навыка.")}
                )

        return attrs
