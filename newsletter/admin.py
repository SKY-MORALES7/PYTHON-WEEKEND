from django.contrib import admin, messages
from django.utils import timezone
from .models import Newsletter, NewsletterSubscriber
from subscribers.models import Subscriber
from core.utils import send_newsletter_broadcast

@admin.register(Newsletter)
class NewsletterAdmin(admin.ModelAdmin):
    list_display = ("subject", "sent_at", "created_at")
    list_filter = ("sent_at",)
    search_fields = ("subject", "content")
    actions = ["send_newsletter_to_subscribers"]

    def save_model(self, request, obj, form, change):
        is_new = not change
        super().save_model(request, obj, form, change)
        if is_new:
            count = send_newsletter_broadcast(obj, request=request)
            if count > 0:
                self.message_user(
                    request,
                    f"Newsletter '{obj.subject}' was created and queued for delivery to {count} active subscriber(s). Each email includes a personalized unsubscribe link.",
                    level=messages.SUCCESS,
                )
            else:
                self.message_user(
                    request,
                    f"Newsletter '{obj.subject}' was saved. No active subscribers found to send to.",
                    level=messages.WARNING,
                )

    def send_newsletter_to_subscribers(self, request, queryset):
        active_count = Subscriber.objects.filter(is_active=True).count()
        if active_count == 0:
            self.message_user(request, "No active subscribers found.", level=messages.WARNING)
            return

        total_queued = 0
        for newsletter in queryset:
            count = send_newsletter_broadcast(newsletter, request=request)
            total_queued += count

        self.message_user(
            request,
            f"Successfully queued {queryset.count()} newsletter edition(s) for delivery to {active_count} active subscriber(s) with personalized unsubscribe links.",
            level=messages.SUCCESS,
        )

    send_newsletter_to_subscribers.short_description = "Send selected newsletter(s) to all active subscribers"

def _known_community_emails():
    """Return lowercased set of emails belonging to real users, applicants, or organizers."""
    from django.contrib.auth.models import User
    from applications.models import EventApplication, OrganizerApplication

    emails = set()
    for val in User.objects.exclude(email="").values_list("email", flat=True):
        emails.add(val.strip().lower())
    for val in EventApplication.objects.exclude(email="").values_list("email", flat=True):
        emails.add(val.strip().lower())
    for val in OrganizerApplication.objects.exclude(lead_email="").values_list("lead_email", flat=True):
        emails.add(val.strip().lower())
    return emails


class KnownMemberFilter(admin.SimpleListFilter):
    title = "community match"
    parameter_name = "known_member"

    def lookups(self, request, model_admin):
        return (
            ("yes", "Known participant / user"),
            ("no", "Unknown email (potential bot)"),
        )

    def queryset(self, request, queryset):
        val = self.value()
        if val not in ("yes", "no"):
            return queryset
        known = _known_community_emails()
        matched_ids = [
            pk for pk, em in queryset.values_list("pk", "email")
            if (em or "").strip().lower() in known
        ]
        if val == "yes":
            return queryset.filter(pk__in=matched_ids)
        return queryset.exclude(pk__in=matched_ids)


@admin.register(NewsletterSubscriber)
class NewsletterSubscriberAdmin(admin.ModelAdmin):
    list_display = ("email", "is_active", "known_community_member", "subscribed_at")
    list_filter = ("is_active", KnownMemberFilter, "subscribed_at")
    search_fields = ("email",)
    actions = ["deactivate_selected", "delete_all_inactive_subscribers"]

    def changelist_view(self, request, extra_context=None):
        self._cached_known_emails = _known_community_emails()
        try:
            return super().changelist_view(request, extra_context=extra_context)
        finally:
            self._cached_known_emails = None

    @admin.display(description="Known Member", boolean=True)
    def known_community_member(self, obj):
        known = getattr(self, "_cached_known_emails", None)
        if known is None:
            known = _known_community_emails()
        return (obj.email or "").strip().lower() in known

    @admin.action(description="Deactivate selected subscribers")
    def deactivate_selected(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f"Deactivated {updated} subscriber(s).", level=messages.SUCCESS)

    @admin.action(description="Purge ALL inactive (unsubscribed) subscribers")
    def delete_all_inactive_subscribers(self, request, queryset):
        deleted_count, _ = Subscriber.objects.filter(is_active=False).delete()
        self.message_user(
            request,
            f"Deleted {deleted_count} inactive/unsubscribed subscriber(s).",
            level=messages.SUCCESS,
        )
