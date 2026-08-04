from django.db import migrations

# Seed-данные справочника навыков для dev. get_or_create → идемпотентно:
# повторный migrate (или docker compose up после down -v) не падает на дубликатах.
SKILLS = [
    ("Python", "PROGRAMMING"),
    ("JavaScript", "PROGRAMMING"),
    ("Go", "PROGRAMMING"),
    ("SQL", "PROGRAMMING"),
    ("English", "LANGUAGES"),
    ("Spanish", "LANGUAGES"),
    ("Chinese", "LANGUAGES"),
    ("Photoshop", "DESIGN"),
    ("Figma", "DESIGN"),
    ("UI/UX Design", "DESIGN"),
    ("Guitar", "MUSIC"),
    ("Piano", "MUSIC"),
    ("Vocals", "MUSIC"),
    ("Marketing", "BUSINESS"),
    ("Sales", "BUSINESS"),
    ("Project Management", "BUSINESS"),
    ("Yoga", "FITNESS"),
    ("Crossfit", "FITNESS"),
    ("Italian cuisine", "COOKING"),
    ("Baking", "COOKING"),
    ("Public speaking", "OTHER"),
]


def create_skills(apps, schema_editor):
    Skill = apps.get_model("skills", "Skill")
    for title, category in SKILLS:
        Skill.objects.get_or_create(title=title, defaults={"category": category})


def remove_skills(apps, schema_editor):
    Skill = apps.get_model("skills", "Skill")
    Skill.objects.filter(title__in=[title for title, _ in SKILLS]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("skills", "0002_alter_skill_options"),
    ]

    operations = [
        migrations.RunPython(create_skills, reverse_code=remove_skills),
    ]
