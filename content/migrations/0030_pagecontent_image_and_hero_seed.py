from django.db import migrations, models


def seed_home_hero_image(apps, schema_editor):
    PageContent = apps.get_model("content", "PageContent")
    PageContent.objects.update_or_create(
        key="home_hero_image",
        defaults={
            "page": "home",
            "label": "Hero — Background Image",
            "admin_help_text": (
                "Upload a wide landscape photo (recommended 1920x1080 or larger, JPG/WebP) "
                "for the Home Page hero background. Clear the image to revert to the default banner."
            ),
            "content_type": "image",
        },
    )


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0029_revoke_blog_organizer_perms"),
    ]

    operations = [
        migrations.AddField(
            model_name="pagecontent",
            name="image",
            field=models.ImageField(
                blank=True,
                help_text="Used for image content blocks (e.g. Home Page hero background). Clear to revert to the default image.",
                null=True,
                upload_to="site_content/",
            ),
        ),
        migrations.AlterField(
            model_name="pagecontent",
            name="content_type",
            field=models.CharField(
                choices=[
                    ("text", "Plain text (single line)"),
                    ("richtext", "Rich text (multi-paragraph)"),
                    ("image", "Image upload"),
                ],
                default="text",
                help_text="'Plain text' for short labels/headings; 'Rich text' for paragraphs; 'Image upload' for banners.",
                max_length=20,
            ),
        ),
        migrations.RunPython(seed_home_hero_image, noop_reverse),
    ]
