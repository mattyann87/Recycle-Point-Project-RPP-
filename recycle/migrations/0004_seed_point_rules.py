from django.db import migrations


def seed_point_rules(apps, schema_editor):
    PointRule = apps.get_model("recycle", "PointRule")
    PointRule.objects.get_or_create(material="pet", defaults={"points_per_item": 10})
    PointRule.objects.get_or_create(material="can", defaults={"points_per_item": 5})


class Migration(migrations.Migration):
    dependencies = [
        ("recycle", "0003_pointrule"),
    ]

    operations = [
        migrations.RunPython(seed_point_rules, migrations.RunPython.noop),
    ]
