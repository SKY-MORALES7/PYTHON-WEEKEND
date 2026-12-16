from django.db import migrations, models
from django.utils import timezone


def backfill_existing_published_posts(apps, schema_editor):
    """
    Mark already-published historical blog posts as already notified so editing
    an old post later does not accidentally email all subscribers.
    """
    BlogPost = apps.get_model("content", "BlogPost")
    now = timezone.now()
    for post in BlogPost.objects.filter(published=True, newsletter_notified_at__isnull=True):
        post.newsletter_notified_at = post.published_at or now
        post.save(update_fields=["newsletter_notified_at"])


def reverse_backfill(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0031_swap_header_events_and_support_order"),
    ]

    operations = [
        migrations.AddField(
            model_name="blogpost",
            name="notify_subscribers",
            field=models.BooleanField(
                default=True,
                help_text="Automatically email active newsletter subscribers when this post is first published.",
            ),
        ),
        migrations.AddField(
            model_name="blogpost",
            name="newsletter_notified_at",
            field=models.DateTimeField(
                blank=True,
                help_text="Timestamp when active newsletter subscribers were notified about this post.",
                null=True,
            ),
        ),
        migrations.RunPython(backfill_existing_published_posts, reverse_backfill),
    ]
