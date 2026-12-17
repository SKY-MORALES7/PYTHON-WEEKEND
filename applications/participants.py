"""Participant portal account & email helpers.

When an organizer approves an attendee application, a non-staff Django User
account (is_staff=False, is_superuser=False) is provisioned for the participant
(or reused if one already exists for the email) so they can log into the
dedicated Participant Portal (/portal/) without ever having access to /admin/.
"""
import logging
import re
import secrets
import string
import threading

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.contrib.auth.tokens import default_token_generator
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.html import escape
from django.utils.http import urlsafe_base64_encode

logger = logging.getLogger(__name__)

PASSWORD_ALPHABET = string.ascii_letters + string.digits
PARTICIPANTS_GROUP_NAME = "Participants"


def _generate_password(length=10):
    return "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(length))


def _generate_username(full_name):
    first = (full_name or "").strip().split(" ")[0]
    base = re.sub(r"[^a-zA-Z]", "", first).title() or "Participant"
    while True:
        candidate = f"{base}{secrets.randbelow(9000) + 1000}"
        if not User.objects.filter(username__iexact=candidate).exists():
            return candidate


def provision_participant_account(application):
    """Return (user, plain_password_or_None, created).

    - Called ONLY when an attendee application is approved.
    - Always keeps is_staff=False and is_superuser=False for newly created
      participant accounts so /admin/ remains inaccessible.
    - Existing accounts (returning participants or organizers using the same
      email) are NEVER modified and their current password is preserved.
    """
    email = (application.email or "").strip().lower()
    if not email or "@" not in email:
        return None, None, False

    participants_group, _ = Group.objects.get_or_create(name=PARTICIPANTS_GROUP_NAME)

    user = User.objects.filter(email__iexact=email).first()
    if user:
        if not user.is_staff:
            user.groups.add(participants_group)
        return user, None, False

    parts = (application.full_name or "").strip().split(" ", 1)
    password = _generate_password()
    user = User.objects.create_user(
        username=_generate_username(application.full_name),
        email=email,
        password=password,
        first_name=parts[0][:150],
        last_name=(parts[1] if len(parts) > 1 else "")[:150],
        is_staff=False,
        is_superuser=False,
    )
    user.groups.add(participants_group)
    from .models import ParticipantProfile
    ParticipantProfile.objects.update_or_create(
        user=user,
        defaults={"must_change_password": True},
    )
    return user, password, True


def get_participant_initials(user):
    """Return 1-2 uppercase initials from the participant's name (or username fallback)."""
    if not user or not getattr(user, "is_authenticated", False):
        return "PW"

    first = (getattr(user, "first_name", "") or "").strip()
    last = (getattr(user, "last_name", "") or "").strip()
    if first and last:
        return f"{first[0]}{last[0]}".upper()

    full = f"{first} {last}".strip()
    if full:
        parts = [p for p in full.split() if p]
        if len(parts) >= 2:
            return f"{parts[0][0]}{parts[1][0]}".upper()
        return parts[0][:2].upper()

    username = (getattr(user, "username", "") or "").strip()
    return (username[:2] or "PW").upper()


def get_participant_avatar_url(user):
    """Safely return the participant's uploaded avatar URL, or None if not set."""
    if not user or not getattr(user, "is_authenticated", False):
        return None
    try:
        profile = user.participant_profile
        if profile and profile.avatar:
            return profile.avatar.url
    except Exception:
        return None
    return None


def participant_must_change_password(user):
    """Return True if the participant is still on their auto-generated temporary password."""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    try:
        return bool(user.participant_profile.must_change_password)
    except Exception:
        return False


def get_participant_notifications(user):
    """Return active PortalNotifications targeted to this participant (newest first)."""
    from django.db.models import Q
    from .models import PortalNotification

    if not user or not getattr(user, "is_authenticated", False):
        return PortalNotification.objects.none()

    try:
        approved_event_ids = list(
            get_participant_applications(user)
            .exclude(event_id__isnull=True)
            .values_list("event_id", flat=True)
            .distinct()
        )
        audience_q = Q(audience="all") | Q(audience="user", recipient=user)
        if approved_event_ids:
            audience_q |= Q(audience="event", event_id__in=approved_event_ids)
        return (
            PortalNotification.objects.filter(is_active=True)
            .filter(audience_q)
            .select_related("event")
            .distinct()
            .order_by("-created_at", "-id")
        )
    except Exception:
        return PortalNotification.objects.none()


def get_unread_notification_count(user):
    """Return count of unread PortalNotifications for this participant."""
    from .models import PortalNotificationRead

    if not user or not getattr(user, "is_authenticated", False):
        return 0
    try:
        visible_qs = get_participant_notifications(user)
        read_ids = PortalNotificationRead.objects.filter(user=user).values_list("notification_id", flat=True)
        return visible_qs.exclude(pk__in=read_ids).count()
    except Exception:
        return 0


def is_event_organizer(event, email="", user=None):
    """Return True if the email or logged-in non-superuser belongs to the event's lead organizer or co-organizers."""
    if not event:
        return False

    if user is not None and getattr(user, "is_authenticated", False) and not getattr(user, "is_superuser", False):
        if event.owner_id == user.pk or event.co_organizers.filter(pk=user.pk).exists():
            return True

    clean_email = (email or "").strip().lower()
    if clean_email and "@" in clean_email:
        if event.owner_id and event.owner and (event.owner.email or "").strip().lower() == clean_email:
            return True
        if event.co_organizers.filter(email__iexact=clean_email).exists():
            return True

    return False


def is_approved_participant(user):
    """Return True only if this user has at least one approved EventApplication."""
    from .models import EventApplication

    if not user or not user.is_authenticated or not user.is_active or not user.email:
        return False

    return EventApplication.objects.filter(
        email__iexact=user.email,
        status="approved",
    ).exists()


def get_participant_applications(user):
    """Return approved EventApplications strictly belonging to this user's email."""
    from .models import EventApplication

    if not user or not user.is_authenticated or not user.email:
        return EventApplication.objects.none()

    return (
        EventApplication.objects.filter(
            email__iexact=user.email,
            status="approved",
        )
        .select_related("event", "form")
        .prefetch_related("answers__question")
        .order_by("-created_at", "-id")
    )


def send_participant_password_reset_email(user, request=None):
    """Send a branded Participant Portal password reset link via Resend."""
    from core.security import is_email_sending_enabled
    from core.utils import send_resend_email

    if not is_email_sending_enabled() or not user or not user.email:
        return

    uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    reset_path = reverse(
        "applications:portal_password_reset_confirm",
        kwargs={"uidb64": uidb64, "token": token},
    )

    if request is not None:
        reset_url = request.build_absolute_uri(reset_path)
    else:
        site_url = getattr(settings, "SITE_URL", "https://pythonweekend.org").rstrip("/")
        reset_url = f"{site_url}{reset_path}"

    site_name = getattr(settings, "SITE_NAME", "Python Weekend")
    from_email = settings.DEFAULT_FROM_EMAIL
    greeting_name = user.first_name or user.username

    subject = f"Reset Your {site_name} Participant Portal Password"
    text_body = (
        f"Hi {greeting_name},\n\n"
        f"We received a request to reset the password for your {site_name} Participant Portal account "
        f"(Username: {user.username}).\n\n"
        f"Click the link below to set a new password:\n"
        f"{reset_url}\n\n"
        f"If you did not request a password reset, you can safely ignore this email.\n\n"
        f"Best regards,\nThe {site_name} Team\n"
    )
    html_body = f"""<!DOCTYPE html>
<html>
<body style="margin: 0; padding: 24px 12px; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #16213e;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; background-color: #ffffff; border: 3px solid #16213e; box-shadow: 6px 6px 0px #16213e;">
          <tr>
            <td style="background-color: #16213e; padding: 22px 26px;">
              <span style="background-color: #FFD43B; color: #16213e; font-family: monospace; font-size: 11px; font-weight: bold; letter-spacing: 1.5px; text-transform: uppercase; padding: 4px 8px;">
                Participant Portal
              </span>
              <h1 style="color: #ffffff; margin: 12px 0 0 0; font-size: 22px; font-weight: 800;">Password Reset Request</h1>
            </td>
          </tr>
          <tr>
            <td style="padding: 26px; font-size: 15px; line-height: 1.6; color: #16213e;">
              <p style="margin: 0 0 14px 0;">Hi <strong>{escape(greeting_name)}</strong>,</p>
              <p style="margin: 0 0 14px 0;">We received a request to reset the password for your Participant Portal account (<strong>{escape(user.username)}</strong>).</p>
              <p style="margin: 22px 0;">
                <a href="{reset_url}" style="display: inline-block; background-color: #FFD43B; color: #16213e; font-family: monospace; font-size: 13px; font-weight: 800; text-transform: uppercase; text-decoration: none; padding: 12px 20px; border: 2px solid #16213e; box-shadow: 4px 4px 0 #16213e;">
                  Reset My Password &rarr;
                </a>
              </p>
              <p style="margin: 0 0 14px 0; font-size: 13px; color: #475569;">Or copy this link into your browser:<br><a href="{reset_url}" style="color: #0284c7; word-break: break-all;">{reset_url}</a></p>
              <p style="margin: 16px 0 0 0; font-size: 13px; color: #64748b;">If you did not request this, you can safely ignore this email.</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    def _send():
        try:
            send_resend_email(
                subject=subject,
                message=text_body,
                from_email=from_email,
                recipient_list=[user.email],
                html_message=html_body,
            )
            logger.info(f"Participant password reset email sent to {user.email}")
        except Exception as exc:
            logger.error(f"Failed to send participant password reset email to {user.email}: {exc}")

    threading.Thread(target=_send, daemon=True).start()
