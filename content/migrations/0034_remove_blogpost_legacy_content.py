from django.db import migrations
from django.db.models import F


def migrate_legacy_content_to_sections(apps, schema_editor):
    """
    Preserve any existing BlogPost.content text by moving it into a leading
    BlogSection (order=0) before dropping the legacy content column.
    """
    BlogPost = apps.get_model("content", "BlogPost")
    BlogSection = apps.get_model("content", "BlogSection")

    for post in BlogPost.objects.exclude(content="").exclude(content__isnull=True):
        body = (post.content or "").strip()
        if not body:
            continue
        BlogSection.objects.filter(post=post).update(order=F("order") + 1)
        BlogSection.objects.create(
            post=post,
            order=0,
            heading="",
            body=body,
        )


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0033_blogsection_image"),
    ]

    operations = [
        migrations.RunPython(migrate_legacy_content_to_sections, reverse_noop),
        migrations.RemoveField(
            model_name="blogpost",
            name="content",
        ),
    ]
