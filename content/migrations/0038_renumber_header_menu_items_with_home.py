from django.db import migrations


HEADER_ORDER = [
    ("Home", "/"),
    ("Events", "/events/"),
    ("Volunteer", "#"),
    ("Resources", "/resources/"),
    ("Support Us", "#"),
    ("What's New?", "#"),
    ("Contact Us", "/contact/"),
]


def renumber_header_menu_items_with_home(apps, schema_editor):
    WebsiteMenuItem = apps.get_model("content", "WebsiteMenuItem")
    header_top = WebsiteMenuItem.objects.filter(position="header", parent__isnull=True)

    # Ensure Home exists as a top-level header item
    home_item = header_top.filter(label__iexact="Home").first()
    if not home_item:
        home_item = WebsiteMenuItem.objects.create(
            label="Home",
            url="/",
            position="header",
            parent=None,
            footer_column="",
            order=1,
            is_active=True,
            open_in_new_tab=False,
        )
    else:
        home_item.url = "/"
        home_item.is_active = True
        home_item.order = 1
        home_item.save(update_fields=["url", "is_active", "order"])

    handled_pks = {home_item.pk}

    for order_idx, (label, _default_url) in enumerate(HEADER_ORDER, start=1):
        if label == "Home":
            continue
        item = header_top.filter(label__iexact=label).first()
        if item:
            if item.order != order_idx:
                item.order = order_idx
                item.save(update_fields=["order"])
            handled_pks.add(item.pk)

    # Keep any additional custom top-level header items neatly ordered after the standard links
    next_order = len(HEADER_ORDER) + 1
    for extra in header_top.exclude(pk__in=handled_pks).order_by("order", "label"):
        if extra.order < next_order:
            extra.order = next_order
            extra.save(update_fields=["order"])
        next_order = max(next_order + 1, extra.order + 1)


def reverse_renumber(apps, schema_editor):
    WebsiteMenuItem = apps.get_model("content", "WebsiteMenuItem")
    header_top = WebsiteMenuItem.objects.filter(position="header", parent__isnull=True)
    for order_idx, (label, _) in enumerate(HEADER_ORDER, start=0):
        header_top.filter(label__iexact=label).update(order=order_idx)


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0037_add_header_home_menu_item"),
    ]

    operations = [
        migrations.RunPython(renumber_header_menu_items_with_home, reverse_renumber),
    ]
