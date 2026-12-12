from django.db import migrations


def revoke_blog_permissions(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")

    organizer_group = Group.objects.filter(name="Organizers").first()
    if not organizer_group:
        return

    cts = ContentType.objects.filter(app_label="content", model__in=["blogpost", "blogsection"])
    if cts.exists():
        blog_perms = Permission.objects.filter(content_type__in=cts)
        organizer_group.permissions.remove(*blog_perms)


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0028_update_home_sponsors_partners_content"),
    ]

    operations = [
        migrations.RunPython(revoke_blog_permissions, noop_reverse),
    ]
