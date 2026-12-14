from django.db import migrations


def revoke_flatpage_permissions(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")

    organizer_group = Group.objects.filter(name="Organizers").first()
    if not organizer_group:
        return

    cts = ContentType.objects.filter(app_label="flatpages", model="flatpage")
    if cts.exists():
        flatpage_perms = Permission.objects.filter(content_type__in=cts)
        organizer_group.permissions.remove(*flatpage_perms)


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0007_update_terms_availability_clause"),
    ]

    operations = [
        migrations.RunPython(revoke_flatpage_permissions, noop_reverse),
    ]
