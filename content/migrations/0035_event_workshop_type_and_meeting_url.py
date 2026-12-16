from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0034_remove_blogpost_legacy_content"),
    ]

    operations = [
        migrations.AddField(
            model_name="event",
            name="workshop_type",
            field=models.CharField(
                choices=[("in_person", "In-Person"), ("remote", "Online / Remote")],
                default="in_person",
                help_text="Workshop format selected for this event (In-Person or Online / Remote).",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="event",
            name="meeting_url",
            field=models.URLField(
                blank=True,
                default="",
                help_text="Enter meeting URL if you chose to host this online (e.g. Zoom, Google Meet, or Microsoft Teams link).",
                max_length=500,
                verbose_name="Online meeting URL",
            ),
        ),
    ]
