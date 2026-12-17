from django.db import migrations


def sync_legal_flatpages(apps, schema_editor):
    from core.legal_content import PRIVACY_CONTENT, PRIVACY_TITLE, TERMS_CONTENT, TERMS_TITLE

    FlatPage = apps.get_model("flatpages", "FlatPage")
    Site = apps.get_model("sites", "Site")
    site, _ = Site.objects.get_or_create(
        id=1,
        defaults={"domain": "pythonweekend.org", "name": "Python Weekend"},
    )

    for url, title, content in (
        ("/terms/", TERMS_TITLE, TERMS_CONTENT),
        ("/privacy/", PRIVACY_TITLE, PRIVACY_CONTENT),
    ):
        page, _ = FlatPage.objects.update_or_create(
            url=url,
            defaults={"title": title, "content": content.strip()},
        )
        page.sites.add(site)


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0035_event_workshop_type_and_meeting_url"),
        ("flatpages", "0001_initial"),
        ("sites", "0002_alter_domain_unique"),
    ]

    operations = [
        migrations.RunPython(sync_legal_flatpages, reverse_noop),
    ]
