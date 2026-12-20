from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0015_resequence_existing_form_questions"),
    ]

    operations = [
        migrations.AddField(
            model_name="organizerapplication",
            name="proposed_coaches_volunteers",
            field=models.TextField(
                blank=True,
                default="",
                help_text="Proposed coaches, mentors, or volunteers.",
                verbose_name="Proposed coaches / volunteers",
            ),
        ),
        migrations.AddField(
            model_name="organizerapplication",
            name="proposed_date",
            field=models.DateField(
                blank=True,
                help_text="Proposed date for the workshop.",
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="organizerapplication",
            name="proposed_partners",
            field=models.TextField(
                blank=True,
                default="",
                help_text="Proposed community or institutional partners.",
            ),
        ),
        migrations.AddField(
            model_name="organizerapplication",
            name="proposed_sponsors",
            field=models.TextField(
                blank=True,
                default="",
                help_text="Proposed local or corporate sponsors.",
            ),
        ),
        migrations.AddField(
            model_name="organizerapplication",
            name="proposed_venue",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Proposed physical venue or online platform for the workshop.",
                max_length=300,
            ),
        ),
    ]
