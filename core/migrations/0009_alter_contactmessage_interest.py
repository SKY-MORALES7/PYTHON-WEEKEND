from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0008_revoke_flatpage_organizer_perms"),
    ]

    operations = [
        migrations.AlterField(
            model_name="contactmessage",
            name="interest",
            field=models.CharField(
                choices=[
                    ("attend", "Attend an event"),
                    ("coach", "Volunteer as a coach"),
                    ("sponsor", "Sponsor Python Weekend"),
                    ("partner", "Become a Partner"),
                    ("other", "Something else"),
                ],
                default="other",
                max_length=30,
            ),
        ),
    ]
