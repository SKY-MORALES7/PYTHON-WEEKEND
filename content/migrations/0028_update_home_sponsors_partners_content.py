from django.db import migrations


OLD_PARTNERS_INTROS = {
    (
        "Our partners are organisations that support Python Weekend through programme sponsorship, "
        "local event sponsorship, or approved in-kind contributions."
    ),
    (
        "Our partners are organisations and companies that share our vision of making technology "
        "more inclusive and accessible to everyone."
    ),
}

NEW_PARTNERS_INTRO = (
    "Our partners are organisations and tech communities collaborating with Python Weekend "
    "through global partnerships, local event hosting, and community support."
)


NEW_PAGE_CONTENT = [
    # ── Home: Sponsors & Partners sections (replacing obsolete home_coaches_*) ──
    (
        "home",
        "home_sponsors_heading",
        "Sponsors Section — Heading",
        "Heading for the Sponsors column on the home page, e.g. 'Python Weekend Sponsors'.",
        "text",
        "Python Weekend Sponsors",
    ),
    (
        "home",
        "home_sponsors_intro",
        "Sponsors Section — Intro",
        "Short sentence shown above the sponsor cards on the home page.",
        "text",
        "Python Weekend workshops are free for all attendees thanks to the generous sponsors supporting our community.",
    ),
    (
        "home",
        "home_partners_heading",
        "Partners Section — Heading",
        "Heading for the Partners showcase above the footer on the home page, e.g. 'Our Partners'.",
        "text",
        "Our Partners",
    ),
    (
        "home",
        "home_partners_badge",
        "Partners Section — Badge Subtitle",
        "Short uppercase badge beneath the Partners heading on the home page.",
        "text",
        "Empowered by Our Partners",
    ),
    # ── Sponsors Page (/sponsors/) ──
    (
        "sponsors",
        "sponsors_hero_badge",
        "Sponsors Page — Hero Badge",
        "Small uppercase label above the Sponsors page hero heading.",
        "text",
        "Corporate & Community Sponsors",
    ),
    (
        "sponsors",
        "sponsors_hero_heading",
        "Sponsors Page — Hero Heading",
        "Main H1 heading on the /sponsors/ page.",
        "text",
        "Empowering Free Tech Education",
    ),
    (
        "sponsors",
        "sponsors_hero_intro",
        "Sponsors Page — Hero Intro",
        "Short intro paragraph beneath the Sponsors page heading.",
        "richtext",
        "Python Weekend events are 100% free for all participants thanks to our generous corporate and community sponsors.",
    ),
]


def update_website_content(apps, schema_editor):
    PageContent = apps.get_model("content", "PageContent")

    # 1. Remove obsolete home coaches showcase keys (Coaches Spotlight link remains in Community card)
    PageContent.objects.filter(key__in=["home_coaches_heading", "home_coaches_intro"]).delete()

    # 2. Seed new Home (Sponsors + Partners) and Sponsors page content blocks
    for page, key, label, help_text, content_type, value in NEW_PAGE_CONTENT:
        PageContent.objects.get_or_create(
            key=key,
            defaults={
                "page": page,
                "label": label,
                "admin_help_text": help_text,
                "content_type": content_type,
                "value": value,
            },
        )

    # 3. Refresh Partners page intro copy if it still uses the old sponsor-combined wording
    partners_intro = PageContent.objects.filter(key="partners_hero_intro").first()
    if partners_intro:
        partners_intro.admin_help_text = (
            "One or two sentences beneath the Partners page heading describing community & event partnerships "
            "(separate from Corporate Sponsors)."
        )
        if (partners_intro.value or "").strip() in OLD_PARTNERS_INTROS:
            partners_intro.value = NEW_PARTNERS_INTRO
        partners_intro.save(update_fields=["admin_help_text", "value"])

    try:
        from django.core.cache import cache
        cache.delete("site_page_content_map")
    except Exception:
        pass


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("content", "0027_alter_pagecontent_page"),
    ]

    operations = [
        migrations.RunPython(update_website_content, noop_reverse),
    ]
