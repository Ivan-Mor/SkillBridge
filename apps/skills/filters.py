import django_filters

from .models import Skill


class SkillFilter(django_filters.FilterSet):
    """Фильтр каталога: ?category=PROGRAMMING (или список через запятую)."""

    category = django_filters.CharFilter(
        method="filter_category",
        help_text="Slug категории; несколько — через запятую (PROGRAMMING,DESIGN).",
    )

    class Meta:
        model = Skill
        fields = ["category"]

    def filter_category(self, queryset, name, value):
        slugs = [slug.strip() for slug in value.split(",") if slug.strip()]
        if not slugs:
            return queryset
        return queryset.filter(categories__slug__in=slugs).distinct()
