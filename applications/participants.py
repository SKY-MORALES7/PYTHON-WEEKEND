"""Participant portal account & email helpers.

Provisions non-staff Django User accounts (is_staff=False, is_superuser=False)
for event applicants so they can log into the dedicated Participant Portal
(/portal/) without ever having access to /admin/.
"""
import logging
import re
import secrets
import string
import threading

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.contrib.auth.tokens import default_token_generator
from django.db.models import Q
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


def get_or_create_participant_profile(user, default_must_change=False):
    from .models import ParticipantProfile

    profile, _ = ParticipantProfile.objects.get_or_create(
        user=user,
        defaults={"must_change_password": default_must_change},
    )
    return profile


def provision_participant_account(application):
    """Return (user, plain_password_or_None, created).

    - Always keeps is_staff=False and is_superuser=False for newly created
      participant accounts so /admin/ remains inaccessible.
    - Links application.user to the resolved User record.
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
        get_or_create_participant_profile(user, default_must_change=False)
        if application.pk and application.user_id != user.pk:
            application.user = user
            application.__class__.objects.filter(pk=application.pk).update(user=user)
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
    get_or_create_participant_profile(user, default_must_change=True)

    if application.pk and application.user_id != user.pk:
        application.user = user
        application.__class__.objects.filter(pk=application.pk).update(user=user)

    return user, password, True


def get_participant_applications(user):
    """Return all EventApplications strictly belonging to this user."""
    from .models import EventApplication

    if not user or not user.is_authenticated:
        return EventApplication.objects.none()

    filters = Q(user=user)
    if user.email:
        filters |= Q(email__iexact=user.email)

    return (
        EventApplication.objects.filter(filters)
        .select_related("event", "form")
        .prefetch_related("answers__question")
        .distinct()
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
