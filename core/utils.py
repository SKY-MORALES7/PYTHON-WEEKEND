import html
import json
import logging
import re
import threading
import time
import urllib.error
import urllib.request

from django.conf import settings
from django.core.mail import send_mail
from django.core.signing import BadSignature, SignatureExpired, dumps, loads
from django.urls import reverse
from django.utils.html import escape
from .security import is_email_sending_enabled

logger = logging.getLogger(__name__)


def _sanitize_header(value):
    """Strip CR and LF to prevent email header injection."""
    return re.sub(r"[\r\n]+", " ", str(value or "")).strip()


def send_resend_email(subject, message, from_email, recipient_list, html_message=None, extra_headers=None, **kwargs):
    """
    Sends email via Resend's HTTPS REST API (https://api.resend.com/emails) over port 443.
    This avoids cloud platform (Render, EC2, Heroku) SMTP port blocks (25, 465, 587)
    and prevents Gunicorn worker timeout kills.
    Falls back to standard Django send_mail if RESEND_API_KEY is not configured.
    """
    import os
    raw_key = (
        getattr(settings, "RESEND_API_KEY", "")
        or getattr(settings, "EMAIL_HOST_PASSWORD", "")
        or os.environ.get("RESEND_API_KEY", "")
    )
    api_key = str(raw_key).strip().strip('"').strip("'")
    clean_from = str(from_email or "").strip().strip('"').strip("'")
    recipients = recipient_list if isinstance(recipient_list, list) else [recipient_list]
    recipients = [str(r).strip() for r in recipients if r and str(r).strip()]
    if not recipients:
        return

    fail_silently = kwargs.get("fail_silently", False)

    if not api_key:
        logger.info(f"No Resend API key found. Falling back to Django send_mail for {recipients}...")
        send_mail(
            subject=subject,
            message=message,
            from_email=clean_from,
            recipient_list=recipients,
            html_message=html_message,
            fail_silently=fail_silently,
        )
        return

    url = "https://api.resend.com/emails"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "Python-Weekend-App/1.0",
    }

    payload = {
        "from": clean_from,
        "to": recipients,
        "subject": subject,
        "text": message,
    }
    if html_message:
        payload["html"] = html_message
    if extra_headers and isinstance(extra_headers, dict):
        payload["headers"] = {
            _sanitize_header(k): _sanitize_header(v)
            for k, v in extra_headers.items()
            if k and v
        }

    data = json.dumps(payload).encode("utf-8")

    def _post_once():
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=12) as response:
            return response.read().decode("utf-8")

    try:
        try:
            res_body = _post_once()
        except urllib.error.HTTPError as rate_err:
            if rate_err.code == 429:
                logger.warning("Resend HTTP 429 rate limit hit; retrying once after 1.2s...")
                time.sleep(1.2)
                res_body = _post_once()
            else:
                raise
        logger.info(f"Resend HTTP API email sent successfully to {recipients}: {res_body}")
        return res_body
    except urllib.error.HTTPError as e:
        err_detail = e.read().decode("utf-8", errors="ignore")
        logger.error(f"Resend HTTP API returned HTTP {e.code}: {err_detail}. Falling back to send_mail...")
        try:
            send_mail(
                subject=subject,
                message=message,
                from_email=clean_from,
                recipient_list=recipients,
                html_message=html_message,
                fail_silently=fail_silently,
            )
        except Exception as fallback_err:
            logger.error(f"Fallback send_mail also failed: {fallback_err}")
            raise RuntimeError(f"Resend HTTP API error ({e.code}): {err_detail}")
    except Exception as e:
        logger.error(f"Failed to send via Resend HTTP API ({e}). Falling back to send_mail...")
        send_mail(
            subject=subject,
            message=message,
            from_email=clean_from,
            recipient_list=recipients,
            html_message=html_message,
            fail_silently=fail_silently,
        )


# ─── Newsletter Unsubscribe Helpers ──────────────────────────────────────────

def generate_unsubscribe_token(email):
    """Generate a tamper-proof signed token encoding the subscriber's email."""
    clean_email = email.strip().lower()
    return dumps(clean_email, salt="pw-newsletter-unsub")


def verify_unsubscribe_token(token, max_age=60 * 60 * 24 * 365):
    """
    Verify and decode the signed unsubscribe token.
    Defaults to 1 year validity. Returns email if valid, or None.
    """
    if not token:
        return None
    try:
        email = loads(token, salt="pw-newsletter-unsub", max_age=max_age)
        return str(email).strip().lower()
    except (BadSignature, SignatureExpired, Exception) as e:
        logger.warning(f"Invalid or expired unsubscribe token: {e}")
        return None


def get_unsubscribe_url(email, request=None):
    """Build the absolute URL for 1-click unsubscribe."""
    token = generate_unsubscribe_token(email)
    try:
        path = reverse("core:newsletter_unsubscribe_token", kwargs={"token": token})
    except Exception:
        path = f"/newsletter/unsubscribe/{token}/"

    if request:
        return request.build_absolute_uri(path)

    site_url = getattr(settings, "SITE_URL", "https://pythonweekend.org").rstrip("/")
    return f"{site_url}{path}"


def format_newsletter_content(raw_content, unsubscribe_url):
    """
    Formats newsletter content into plain text and rich HTML,
    ensuring 'Click here to unsubscribe' (with 'here' as the link) is always present.
    """
    site_name = getattr(settings, "SITE_NAME", "Python Weekend")

    # 1. Plain text format
    text_message = (
        f"{raw_content.strip()}\n\n"
        f"----------------------------------------\n"
        f"You are receiving this email because you subscribed to {site_name} Dispatch.\n"
        f"Click here to unsubscribe: {unsubscribe_url}\n"
    )

    # 2. HTML format
    # If the author used HTML tags, preserve them; otherwise convert newlines to paragraphs
    if "<p>" in raw_content or "<br>" in raw_content or "<div>" in raw_content:
        body_html = raw_content
    else:
        paragraphs = [p.strip() for p in raw_content.split("\n\n") if p.strip()]
        body_html = "".join(f"<p style='margin: 0 0 16px 0; line-height: 1.6;'>{escape(p).replace(chr(10), '<br>')}</p>" for p in paragraphs)

    html_message = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{site_name} Dispatch</title>
</head>
<body style="margin: 0; padding: 24px 12px; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #16213e;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 620px; background-color: #ffffff; border: 3px solid #16213e; box-shadow: 6px 6px 0px #16213e;">
          <!-- Header Banner -->
          <tr>
            <td style="background-color: #16213e; padding: 24px 28px; border-bottom: 3px solid #16213e;">
              <span style="display: inline-block; background-color: #0284c7; color: #ffffff; font-family: monospace; font-size: 11px; font-weight: bold; letter-spacing: 1.5px; text-transform: uppercase; padding: 4px 8px; border: 1.5px solid #16213e;">
                Dispatch Newsletter
              </span>
              <h1 style="color: #ffffff; margin: 12px 0 0 0; font-size: 24px; font-weight: 800; text-transform: uppercase; letter-spacing: -0.5px;">
                {site_name}
              </h1>
            </td>
          </tr>

          <!-- Main Content -->
          <tr>
            <td style="padding: 28px; font-size: 15px; line-height: 1.6; color: #16213e;">
              {body_html}
            </td>
          </tr>

          <!-- Footer with Unsubscribe -->
          <tr>
            <td style="background-color: #f8fafc; padding: 20px 28px; border-top: 2px solid #e2e8f0; font-size: 12px; color: #64748b; line-height: 1.6;">
              <p style="margin: 0 0 8px 0;">
                You are receiving this update because you subscribed to the <strong>{site_name} Dispatch</strong>.
              </p>
              <p style="margin: 0;">
                Don't want to receive these emails? Click <a href="{unsubscribe_url}" style="color: #0284c7; text-decoration: underline; font-weight: bold;">here</a> to unsubscribe.
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    return text_message, html_message


def send_newsletter_broadcast(newsletter, request=None):
    """
    Delivers a newsletter to all active subscribers.
    Each subscriber receives a personalized unsubscribe link.
    Runs asynchronously in a background thread to prevent blocking requests.
    """
    from subscribers.models import Subscriber
    from django.utils import timezone

    if not is_email_sending_enabled():
        logger.info("Email sending disabled via EMAIL_ENABLED=False. Skipping newsletter broadcast.")
        return 0

    active_subscribers = list(
        Subscriber.objects.filter(is_active=True).values_list("email", flat=True)
    )
    if not active_subscribers:
        logger.info(f"No active subscribers found for newsletter '{newsletter.subject}'.")
        return 0

    site_url = getattr(settings, "SITE_URL", "https://pythonweekend.org").rstrip("/")
    if request:
        base_url = request.build_absolute_uri("/").rstrip("/")
    else:
        base_url = site_url

    def _broadcast_worker():
        sent_count = 0
        from_email = settings.DEFAULT_FROM_EMAIL
        total = len(active_subscribers)
        for idx, sub_email in enumerate(active_subscribers):
            try:
                token = generate_unsubscribe_token(sub_email)
                unsub_url = f"{base_url}/newsletter/unsubscribe/{token}/"
                text_msg, html_msg = format_newsletter_content(newsletter.content, unsub_url)

                send_resend_email(
                    subject=newsletter.subject,
                    message=text_msg,
                    from_email=from_email,
                    recipient_list=[sub_email],
                    html_message=html_msg,
                    extra_headers={"List-Unsubscribe": f"<{unsub_url}>"},
                )
                sent_count += 1
            except Exception as err:
                logger.error(f"Failed to deliver newsletter '{newsletter.subject}' to {sub_email}: {err}")
            if idx < total - 1:
                time.sleep(0.6)

        logger.info(f"Broadcast completed for '{newsletter.subject}': successfully sent to {sent_count}/{total} subscribers.")

    thread = threading.Thread(target=_broadcast_worker, daemon=True)
    thread.start()

    # Mark as sent immediately
    newsletter.sent_at = timezone.now()
    newsletter.save(update_fields=["sent_at"])
    return len(active_subscribers)


# ─── Blog Post Email Notification Helpers ────────────────────────────────────

def format_blog_post_email(title, preview_text, post_url, unsubscribe_url, author="", published_date_str=""):
    """
    Build plain-text and clean text-only HTML email for a newly published blog post.
    Includes a 3-4 line paragraph preview, an underlined blue 'Read more' link to the post,
    and a personalized 1-click unsubscribe link shared with the newsletter system.
    """
    site_name = getattr(settings, "SITE_NAME", "Python Weekend")
    clean_title = _sanitize_header(title)
    clean_preview = (preview_text or "").strip() or f"We just published a new article on {site_name}."
    clean_author = _sanitize_header(author) if author else ""

    meta_parts = []
    if clean_author:
        meta_parts.append(f"By {clean_author}")
    if published_date_str:
        meta_parts.append(published_date_str)
    meta_line = " • ".join(meta_parts)

    subject = f"New Blog Post: {clean_title} — {site_name}"

    text_lines = [
        f"New Blog Post on {site_name}",
        "=" * (len(site_name) + 17),
        "",
        clean_title,
    ]
    if meta_line:
        text_lines.append(meta_line)
    text_lines.extend([
        "",
        clean_preview,
        "",
        f"Read more: {post_url}",
        "",
        "----------------------------------------",
        f"You are receiving this email because you subscribed to the {site_name} Dispatch (newsletters & new blog posts).",
        f"Click here to unsubscribe: {unsubscribe_url}",
    ])
    text_message = "\n".join(text_lines) + "\n"

    meta_html = (
        f'<p style="margin: 0 0 18px 0; font-size: 13px; color: #64748b; font-weight: 500;">{escape(meta_line)}</p>'
        if meta_line
        else ""
    )

    html_message = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{escape(subject)}</title>
  <style>
    a.pw-read-more {{
      color: #0284c7 !important;
      text-decoration: underline !important;
    }}
    a.pw-read-more:hover,
    a.pw-read-more:focus,
    a.pw-read-more:active {{
      color: #1d4ed8 !important;
      text-decoration: underline !important;
    }}
  </style>
</head>
<body style="margin: 0; padding: 24px 12px; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #16213e;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 620px; background-color: #ffffff; border: 3px solid #16213e; box-shadow: 6px 6px 0px #16213e;">
          <!-- Header Banner -->
          <tr>
            <td style="background-color: #16213e; padding: 24px 28px; border-bottom: 3px solid #16213e;">
              <span style="display: inline-block; background-color: #0284c7; color: #ffffff; font-family: monospace; font-size: 11px; font-weight: bold; letter-spacing: 1.5px; text-transform: uppercase; padding: 4px 8px; border: 1.5px solid #16213e;">
                New Blog Post
              </span>
              <h1 style="color: #ffffff; margin: 12px 0 0 0; font-size: 24px; font-weight: 800; text-transform: uppercase; letter-spacing: -0.5px;">
                {escape(site_name)}
              </h1>
            </td>
          </tr>

          <!-- Main Content (Text-Only) -->
          <tr>
            <td style="padding: 28px; font-size: 15px; line-height: 1.65; color: #16213e;">
              <h2 style="margin: 0 0 8px 0; font-size: 22px; line-height: 1.3; font-weight: 800; color: #16213e;">
                {escape(clean_title)}
              </h2>
              {meta_html}
              <p style="margin: 0 0 18px 0; font-size: 15px; line-height: 1.65; color: #334155;">
                {escape(clean_preview)}
              </p>
              <p style="margin: 0;">
                <a href="{escape(post_url)}" class="pw-read-more" style="color: #0284c7; text-decoration: underline; font-weight: 700; font-size: 15px;">Read more &rarr;</a>
              </p>
            </td>
          </tr>

          <!-- Footer with Unified Unsubscribe -->
          <tr>
            <td style="background-color: #f8fafc; padding: 20px 28px; border-top: 2px solid #e2e8f0; font-size: 12px; color: #64748b; line-height: 1.6;">
              <p style="margin: 0 0 8px 0;">
                You are receiving this update because you subscribed to the <strong>{escape(site_name)} Dispatch</strong> (newsletters &amp; new blog posts).
              </p>
              <p style="margin: 0;">
                Don't want to receive these emails? Click <a href="{escape(unsubscribe_url)}" style="color: #0284c7; text-decoration: underline; font-weight: bold;">here</a> to unsubscribe.
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    return subject, text_message, html_message


def send_blog_post_notification(post, request=None, recipient_override=None, throttle_seconds=0.6):
    """
    Notify all active newsletter subscribers about a newly published BlogPost.
    - If `recipient_override` is passed (e.g. admin test preview), sends a single
      preview email immediately to that address without stamping `newsletter_notified_at`.
    - Otherwise, snapshots all post data on the caller thread, stamps
      `newsletter_notified_at`, and delivers throttled personalized emails in a
      background daemon thread.
    """
    from content.models import BlogPost
    from subscribers.models import Subscriber
    from django.utils import timezone

    if not is_email_sending_enabled():
        logger.info("Email sending disabled via EMAIL_ENABLED=False. Skipping blog post notification.")
        return 0

    if not recipient_override and not post.published:
        logger.info(f"BlogPost '{post.title}' is not published. Skipping subscriber notification.")
        return 0

    site_url = getattr(settings, "SITE_URL", "https://pythonweekend.org").rstrip("/")
    if request:
        base_url = request.build_absolute_uri("/").rstrip("/")
    else:
        base_url = site_url

    post_url = f"{base_url}{post.get_absolute_url()}"
    title_snapshot = post.title
    author_snapshot = post.author or ""
    preview_snapshot = post.get_email_preview(max_chars=300)
    published_dt = post.published_at or timezone.now()
    published_date_str = published_dt.strftime("%B %d, %Y").replace(" 0", " ")
    from_email = settings.DEFAULT_FROM_EMAIL

    # Single test preview mode (synchronous so admin gets instant feedback)
    if recipient_override:
        clean_target = _sanitize_header(recipient_override).lower()
        if not clean_target or "@" not in clean_target:
            return 0
        token = generate_unsubscribe_token(clean_target)
        unsub_url = f"{base_url}/newsletter/unsubscribe/{token}/"
        subject, text_msg, html_msg = format_blog_post_email(
            title=title_snapshot,
            preview_text=preview_snapshot,
            post_url=post_url,
            unsubscribe_url=unsub_url,
            author=author_snapshot,
            published_date_str=published_date_str,
        )
        send_resend_email(
            subject=f"[PREVIEW] {subject}",
            message=text_msg,
            from_email=from_email,
            recipient_list=[clean_target],
            html_message=html_msg,
            extra_headers={"List-Unsubscribe": f"<{unsub_url}>"},
        )
        logger.info(f"Blog post test preview for '{title_snapshot}' sent to {clean_target}.")
        return 1

    active_subscribers = list(
        Subscriber.objects.filter(is_active=True).values_list("email", flat=True)
    )
    if not active_subscribers:
        logger.info(f"No active subscribers found for blog post '{title_snapshot}'.")
        return 0

    def _blog_broadcast_worker():
        sent_count = 0
        total = len(active_subscribers)
        for idx, sub_email in enumerate(active_subscribers):
            try:
                token = generate_unsubscribe_token(sub_email)
                unsub_url = f"{base_url}/newsletter/unsubscribe/{token}/"
                subject, text_msg, html_msg = format_blog_post_email(
                    title=title_snapshot,
                    preview_text=preview_snapshot,
                    post_url=post_url,
                    unsubscribe_url=unsub_url,
                    author=author_snapshot,
                    published_date_str=published_date_str,
                )
                send_resend_email(
                    subject=subject,
                    message=text_msg,
                    from_email=from_email,
                    recipient_list=[sub_email],
                    html_message=html_msg,
                    extra_headers={"List-Unsubscribe": f"<{unsub_url}>"},
                )
                sent_count += 1
            except Exception as err:
                logger.error(f"Failed to deliver blog alert '{title_snapshot}' to {sub_email}: {err}")
            if throttle_seconds and idx < total - 1:
                time.sleep(throttle_seconds)

        logger.info(
            f"Blog post broadcast completed for '{title_snapshot}': "
            f"sent to {sent_count}/{total} subscribers."
        )

    now = timezone.now()
    BlogPost.objects.filter(pk=post.pk).update(newsletter_notified_at=now)
    post.newsletter_notified_at = now

    thread = threading.Thread(target=_blog_broadcast_worker, daemon=True)
    thread.start()
    return len(active_subscribers)


# ─── Contact Form Notification ───────────────────────────────────────────────

def _deliver_contact_notifications(name, email, interest, message):
    """Worker function executed in a background thread."""
    site_name = getattr(settings, "SITE_NAME", "Python Weekend")
    from_email = settings.DEFAULT_FROM_EMAIL

    # 1. Confirmation email to the submitter (so they know their message went through)
    user_subject = f"We received your message — {site_name}"
    user_text = (
        f"Hi {name},\n\n"
        f"Thank you for contacting {site_name}! We have received your message regarding '{interest.title()}':\n\n"
        f"\"{message}\"\n\n"
        f"Our team will review your inquiry and get back to you shortly.\n\n"
        f"Best regards,\nThe {site_name} Team\n"
        f"{getattr(settings, 'SITE_URL', 'https://pythonweekend.org')}\n"
    )
    user_html = f"""<!DOCTYPE html>
<html>
<body style="margin: 0; padding: 24px 12px; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #16213e;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; background-color: #ffffff; border: 3px solid #16213e; box-shadow: 6px 6px 0px #16213e;">
          <tr>
            <td style="background-color: #16213e; padding: 20px 24px;">
              <span style="color: #FFB800; font-family: monospace; font-size: 13px; font-weight: bold; text-transform: uppercase; letter-spacing: 1px;">{site_name}</span>
              <h2 style="color: #ffffff; margin: 8px 0 0 0; font-size: 20px;">Thank you for reaching out!</h2>
            </td>
          </tr>
          <tr>
            <td style="padding: 24px; font-size: 15px; line-height: 1.6;">
              <p style="margin: 0 0 16px 0;">Hi <strong>{escape(name)}</strong>,</p>
              <p style="margin: 0 0 16px 0;">We've received your inquiry regarding <strong>{escape(interest.title())}</strong>.</p>
              <div style="background-color: #f8fafc; border-left: 4px solid #0284c7; padding: 12px 16px; margin: 16px 0; font-size: 14px; color: #334155;">
                {escape(message).replace(chr(10), '<br>')}
              </div>
              <p style="margin: 16px 0 0 0;">Our team will review your message and get back to you as soon as possible.</p>
            </td>
          </tr>
          <tr>
            <td style="background-color: #f8fafc; padding: 16px 24px; border-top: 1px solid #e2e8f0; font-size: 13px; color: #64748b;">
              Best regards,<br>
              <strong>The {site_name} Team</strong>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    try:
        send_resend_email(
            subject=user_subject,
            message=user_text,
            from_email=from_email,
            recipient_list=[email],
            html_message=user_html,
        )
        logger.info(f"Contact confirmation sent to submitter {email}")
    except Exception as e:
        logger.error(f"Failed to send contact confirmation to {email}: {e}")

    # 2. Alert to internal staff / superusers
    from django.contrib.auth import get_user_model
    User = get_user_model()
    target_team = []
    custom_inbox = getattr(settings, "CONTACT_NOTIFICATION_EMAIL", "").strip()
    if custom_inbox:
        target_team.append(custom_inbox)

    superuser_emails = list(
        User.objects.filter(is_superuser=True, is_active=True)
        .exclude(email="")
        .exclude(email__endswith="@example.com")
        .values_list("email", flat=True)
    )
    for s_email in superuser_emails:
        if s_email not in target_team:
            target_team.append(s_email)

    if not target_team:
        target_team = [from_email]

    staff_subject = f"New Contact Form Submission [{interest.upper()}]: {name}"
    staff_body = (
        f"A new contact message has been submitted on {site_name}.\n\n"
        f"Details:\n"
        f"- Name: {name}\n"
        f"- Email: {email}\n"
        f"- Interest: {interest}\n\n"
        f"Message:\n{message}\n\n"
        f"---\n"
        f"Submitted via the website contact form."
    )

    try:
        send_resend_email(
            subject=staff_subject,
            message=staff_body,
            from_email=from_email,
            recipient_list=target_team,
        )
        logger.info(f"Staff contact alert sent for submission from {email}")
    except Exception as e:
        logger.error(f"Failed to send staff contact alert: {e}")


def send_contact_notifications(contact_submission):
    """
    Asynchronously delivers contact form acknowledgment to the inquirer
    and notification alert to staff.
    """
    if not is_email_sending_enabled():
        logger.info("Outbound emails disabled via EMAIL_ENABLED=False. Skipping contact notifications.")
        return

    user_email = _sanitize_header(contact_submission.email)
    user_name = _sanitize_header(getattr(contact_submission, "name", getattr(contact_submission, "full_name", "Friend")))
    interest = _sanitize_header(getattr(contact_submission, "interest", "general")).lower()
    user_message = getattr(contact_submission, "message", "")

    if not user_email or "@" not in user_email:
        return

    thread = threading.Thread(
        target=_deliver_contact_notifications,
        args=(user_name, user_email, interest, user_message),
        daemon=True,
    )
    thread.start()
    logger.info(f"Contact notification worker started for {user_email}")


# ─── Newsletter Welcome ──────────────────────────────────────────────────────

def _deliver_newsletter_welcome(email, request=None):
    """Send welcome email with personalized unsubscribe link in a background thread."""
    site_name = getattr(settings, "SITE_NAME", "Python Weekend")
    unsub_url = get_unsubscribe_url(email, request=request)

    subject = f"Welcome to the {site_name} Dispatch!"
    message_body = (
        f"Hello!\n\n"
        f"Thank you for subscribing to the {site_name} newsletter.\n\n"
        f"You will now receive the latest updates, new blog posts, event announcements, and "
        f"opportunities directly in your inbox.\n\n"
        f"Best regards,\nThe {site_name} Team\n\n"
        f"----------------------------------------\n"
        f"Click here to unsubscribe: {unsub_url}\n"
    )

    html_message = f"""<!DOCTYPE html>
<html>
<body style="margin: 0; padding: 24px 12px; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #16213e;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; background-color: #ffffff; border: 3px solid #16213e; box-shadow: 6px 6px 0px #16213e;">
          <tr>
            <td style="background-color: #16213e; padding: 24px 28px;">
              <span style="background-color: #0284c7; color: #ffffff; font-family: monospace; font-size: 11px; font-weight: bold; letter-spacing: 1.5px; text-transform: uppercase; padding: 4px 8px; border: 1.5px solid #16213e;">
                Welcome
              </span>
              <h1 style="color: #ffffff; margin: 12px 0 0 0; font-size: 24px; font-weight: 800;">Welcome to the {site_name} Dispatch!</h1>
            </td>
          </tr>
          <tr>
            <td style="padding: 28px; font-size: 15px; line-height: 1.6; color: #16213e;">
              <p style="margin: 0 0 16px 0;">Hello!</p>
              <p style="margin: 0 0 16px 0;">Thank you for subscribing to the <strong>{site_name}</strong> newsletter.</p>
              <p style="margin: 0 0 16px 0;">You'll receive periodic updates, new blog posts, event announcements, tutorials, and community highlights straight to your inbox.</p>
              <p style="margin: 0;">Warm regards,<br><strong>The {site_name} Team</strong></p>
            </td>
          </tr>
          <tr>
            <td style="background-color: #f8fafc; padding: 20px 28px; border-top: 2px solid #e2e8f0; font-size: 12px; color: #64748b; line-height: 1.6;">
              Don't want to receive these emails? Click <a href="{unsub_url}" style="color: #0284c7; text-decoration: underline; font-weight: bold;">here</a> to unsubscribe.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    try:
        send_resend_email(
            subject=subject,
            message=message_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            html_message=html_message,
        )
        logger.info(f"Newsletter welcome sent to {email}")
    except Exception as e:
        logger.error(f"Failed to send newsletter welcome email: {e}")


def send_newsletter_welcome(email, request=None):
    """Starts the welcome email in a background thread."""
    if not is_email_sending_enabled():
        logger.info("Outbound email sending is globally disabled via EMAIL_ENABLED=False. Skipping newsletter welcome.")
        return

    clean_email = _sanitize_header(email)
    if not clean_email or "@" not in clean_email:
        return

    api_key = (getattr(settings, "RESEND_API_KEY", "") or getattr(settings, "EMAIL_HOST_PASSWORD", "")).strip()
    if not api_key:
        logger.warning("Newsletter welcome skipped: RESEND_API_KEY / EMAIL_HOST_PASSWORD is empty or unset.")
        return

    thread = threading.Thread(
        target=_deliver_newsletter_welcome,
        args=(clean_email, request),
        daemon=True,
    )
    thread.start()
    logger.info(f"Newsletter welcome email queued for {clean_email}")