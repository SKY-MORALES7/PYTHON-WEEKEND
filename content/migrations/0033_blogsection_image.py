from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0032_blogpost_newsletter_notification"),
    ]

    operations = [
        migrations.AddField(
            model_name="blogsection",
            name="image",
            field=models.ImageField(
                blank=True,
                help_text="Optional image for this section (displays below the body, styled like the cover image).",
                null=True,
                upload_to="blog/sections/",
            ),
        ),
        migrations.AlterField(
            model_name="blogsection",
            name="heading",
            field=models.CharField(
                blank=True,
                help_text="Optional section heading displayed above this section.",
                max_length=300,
            ),
        ),
        migrations.AlterField(
            model_name="blogsection",
            name="body",
            field=models.TextField(
                blank=True,
                help_text="Prose for this section. Leave a blank line between paragraphs — they will each render as separate paragraphs.",
            ),
        ),
    ]
