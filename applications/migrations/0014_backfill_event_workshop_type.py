from django.db import migrations


def backfill_online_events(apps, schema_editor):
    """Sync workshop_type='remote' onto existing draft/live Events whose lead organizer applied solely for a Remote workshop."""
    Event = apps.get_model("content", "Event")
    OrganizerApplication = apps.get_model("applications", "OrganizerApplication")

    for ev in Event.objects.filter(owner__isnull=False, workshop_type="in_person").select_related("owner"):
        email = (ev.owner.email or "").strip()
        if not email:
            continue
        approved_types = set(
            OrganizerApplication.objects.filter(
                lead_email__iexact=email,
                status="approved",
            ).values_list("workshop_type", flat=True)
        )
        if approved_types == {"remote"}:
            ev.workshop_type = "remote"
            ev.save(update_fields=["workshop_type"])


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0013_portalnotification_portalnotificationread"),
        ("content", "0035_event_workshop_type_and_meeting_url"),
    ]

    operations = [
        migrations.RunPython(backfill_online_events, reverse_noop),
    ]
