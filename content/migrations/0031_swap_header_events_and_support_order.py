from django.db import migrations


def swap_header_events_and_support_order(apps, schema_editor):
    WebsiteMenuItem = apps.get_model("content", "WebsiteMenuItem")
    header_top = WebsiteMenuItem.objects.filter(position="header", parent__isnull=True)
    header_top.filter(label__iexact="Events").update(order=1)
    header_top.filter(label__iexact="Support Us").update(order=4)


def reverse_swap(apps, schema_editor):
    WebsiteMenuItem = apps.get_model("content", "WebsiteMenuItem")
    header_top = WebsiteMenuItem.objects.filter(position="header", parent__isnull=True)
    header_top.filter(label__iexact="Support Us").update(order=1)
    header_top.filter(label__iexact="Events").update(order=4)


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0030_pagecontent_image_and_hero_seed"),
    ]

    operations = [
        migrations.RunPython(swap_header_events_and_support_order, reverse_swap),
    ]
