from django.db import migrations


def grant_eventphoto_permissions(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")

    organizer_group = Group.objects.filter(name="Organizers").first()
    if not organizer_group:
        return

    ct, _ = ContentType.objects.get_or_create(app_label="content", model="eventphoto")
    perms_spec = [
        ("add_eventphoto", "Can add Event Photo"),
        ("change_eventphoto", "Can change Event Photo"),
        ("delete_eventphoto", "Can delete Event Photo"),
        ("view_eventphoto", "Can view Event Photo"),
    ]
    perms = []
    for codename, name in perms_spec:
        perm, _ = Permission.objects.get_or_create(
            content_type=ct,
            codename=codename,
            defaults={"name": name},
        )
        perms.append(perm)

    organizer_group.permissions.add(*perms)


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0025_eventphoto"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [
        migrations.RunPython(grant_eventphoto_permissions, noop_reverse),
    ]
