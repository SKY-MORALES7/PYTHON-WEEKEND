from django.db import migrations
from django.db.models import F


def add_header_home_menu_item(apps, schema_editor):
    WebsiteMenuItem = apps.get_model("content", "WebsiteMenuItem")
    header_top = WebsiteMenuItem.objects.filter(position="header", parent__isnull=True)

    # If any existing non-Home top-level header link already uses order=0, shift them up by 1
    # so Home sits cleanly at order=0 before Events while keeping relative order intact.
    if header_top.exclude(label__iexact="Home").filter(order=0).exists():
        header_top.exclude(label__iexact="Home").update(order=F("order") + 1)

    existing_home = header_top.filter(label__iexact="Home").first()
    if existing_home:
        existing_home.url = "/"
        existing_home.order = 0
        existing_home.is_active = True
        existing_home.save(update_fields=["url", "order", "is_active"])
    else:
        WebsiteMenuItem.objects.create(
            label="Home",
            url="/",
            position="header",
            parent=None,
            footer_column="",
            order=0,
            is_active=True,
            open_in_new_tab=False,
        )


def remove_header_home_menu_item(apps, schema_editor):
    WebsiteMenuItem = apps.get_model("content", "WebsiteMenuItem")
    WebsiteMenuItem.objects.filter(
        position="header",
        parent__isnull=True,
        label__iexact="Home",
        url="/",
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0036_update_terms_and_privacy_flatpages"),
    ]

    operations = [
        migrations.RunPython(add_header_home_menu_item, remove_header_home_menu_item),
    ]
