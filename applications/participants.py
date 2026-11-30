"""Participant portal account helpers.

When an organizer approves an attendee application, a portal account is
provisioned for the participant (or reused if one already exists for the email).
"""
import re
import secrets
import string

from django.contrib.auth.models import User

PASSWORD_ALPHABET = string.ascii_letters + string.digits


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

    A password is only returned for newly created accounts. Existing accounts
    (e.g. returning participants or organizers using the same email) are never
    modified, so their current password keeps working.
    """
    email = (application.email or "").strip()
    user = User.objects.filter(email__iexact=email).first()
    if user:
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
    return user, password, True
