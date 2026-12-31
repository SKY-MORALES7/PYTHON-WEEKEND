from django.db import migrations


def add_participant_portal_to_resources_menu(apps, schema_editor):
    WebsiteMenuItem = apps.get_model("content", "WebsiteMenuItem")

    resources = WebsiteMenuItem.objects.filter(
        position="header",
        parent__isnull=True,
        label__iexact="Resources",
    ).first()
    if not resources:
        return

    children = list(
        WebsiteMenuItem.objects.filter(position="header", parent=resources).order_by("order", "id")
    )

    # Find "Tutorial Extensions" / "Tutorials Extension" so Participant Portal goes right below it
    target_order = None
    for child in children:
        low = (child.label or "").strip().lower()
        if "tutorial" in low and "extension" in low:
            target_order = child.order + 1
            break

    if target_order is None:
        max_order = max((c.order for c in children), default=0)
        target_order = max_order + 1

    existing = WebsiteMenuItem.objects.filter(
        position="header",
        parent=resources,
        label__iexact="Participant Portal",
    ).first()

    # Shift any subsequent siblings down to keep clean ordering
    for sibling in children:
        if existing and sibling.pk == existing.pk:
            continue
        if sibling.order >= target_order:
            sibling.order += 1
            sibling.save(update_fields=["order"])

    if existing:
        existing.url = "/portal/"
        existing.order = target_order
        existing.is_active = True
        existing.save(update_fields=["url", "order", "is_active"])
    else:
        WebsiteMenuItem.objects.create(
            label="Participant Portal",
            url="/portal/",
            position="header",
            parent=resources,
            footer_column="",
            order=target_order,
            is_active=True,
            open_in_new_tab=False,
        )


def remove_participant_portal_from_resources_menu(apps, schema_editor):
    WebsiteMenuItem = apps.get_model("content", "WebsiteMenuItem")
    resources = WebsiteMenuItem.objects.filter(
        position="header",
        parent__isnull=True,
        label__iexact="Resources",
    ).first()
    if resources:
        WebsiteMenuItem.objects.filter(
            position="header",
            parent=resources,
            label__iexact="Participant Portal",
        ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0039_add_event_partner"),
    ]

    operations = [
        migrations.RunPython(
            add_participant_portal_to_resources_menu,
            remove_participant_portal_from_resources_menu,
        ),
    ]
