from django.db import models
from django.conf import settings
from django.contrib.auth.models import User, Group
from django.utils import timezone
from django.utils.text import slugify
from django.core.mail import send_mail
import logging

from content.models import Event


# ─────────────────────────────────────────────
#  EVENT APPLICATION
# ─────────────────────────────────────────────

class EventApplication(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ]
    
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name="event_applications",
        null=True,
        blank=True,
        help_text="The event applied for"
    )
    form = models.ForeignKey(
        'Form',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="event_applications"
    )
    full_name = models.CharField(max_length=150)
    email = models.EmailField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "Event application"
        verbose_name_plural = "Event applications"

    def __str__(self):
        event_title = self.event.title if self.event else "General"
        return f"{self.full_name} - {event_title} ({self.get_status_display()})"


    def send_status_email(self, sync=False):
        """Dispatches approved or rejected email notifications safely via background thread (or synchronously when sync=True)."""
        import threading
        from django.utils.html import escape
        from core.security import is_email_sending_enabled
        from core.utils import send_resend_email

        logger = logging.getLogger(__name__)
        status = self.status
        if status not in ("approved", "rejected") or not self.email:
            return

        site_name = getattr(settings, "SITE_NAME", "Python Weekend")
        site_url = getattr(settings, "SITE_URL", "https://pythonweekend.org").rstrip("/")
        event_name = self.event.title if self.event else "Python Weekend Workshop"
        from_email = settings.DEFAULT_FROM_EMAIL
        applicant_name = self.full_name or "Applicant"
        applicant_email = self.email

        ev = self.event
        is_online_event = bool(ev and getattr(ev, "is_online", False))
        meeting_url = (getattr(ev, "meeting_url", "") or "").strip() if is_online_event else ""

        venue_parts = []
        if ev and not is_online_event:
            if ev.venue_name:
                venue_parts.append(ev.venue_name.strip())
            if ev.location and ev.location.strip() != (ev.venue_name or "").strip():
                venue_parts.append(ev.location.strip())
            if ev.city and ev.city.strip() not in (ev.location or ""):
                venue_parts.append(ev.city.strip())
            if ev.country and ev.country.strip() not in (ev.location or ""):
                venue_parts.append(ev.country.strip())
        if is_online_event:
            venue_display = (ev.venue_name.strip() if (ev and ev.venue_name and ev.venue_name.strip()) else "Online Workshop")
        else:
            venue_display = ", ".join(venue_parts) if venue_parts else "To be announced"

        if ev and ev.start_date:
            from django.utils import timezone
            from zoneinfo import ZoneInfo
            default_tz = ZoneInfo(getattr(settings, "TIME_ZONE", "Africa/Lagos"))
            start_local = timezone.localtime(ev.start_date, default_tz)
            tz_abbr = start_local.strftime("%Z") or "WAT"
            date_display = start_local.strftime("%B %d, %Y")
            time_display = f"{start_local.strftime('%I:%M %p')} {tz_abbr}"
            if ev.end_date:
                end_local = timezone.localtime(ev.end_date, default_tz)
                end_tz_abbr = end_local.strftime("%Z") or tz_abbr
                if end_local.date() == start_local.date():
                    time_display = f"{start_local.strftime('%I:%M %p')} – {end_local.strftime('%I:%M %p')} {end_tz_abbr}"
                else:
                    date_display = f"{start_local.strftime('%B %d, %Y')} – {end_local.strftime('%B %d, %Y')}"
                    time_display = f"Starts at {start_local.strftime('%I:%M %p')} {tz_abbr}"
        else:
            date_display = "To be announced"
            time_display = "To be announced"

        portal_text = ""
        portal_html = ""
        if status == "approved":
            from applications.participants import provision_participant_account
            portal_url = getattr(self, "_portal_login_url", None) or f"{site_url}/portal/login/"
            try:
                p_user, p_password, _created = provision_participant_account(self)
            except Exception as e:
                logger.error(f"Failed to provision participant account for {applicant_email}: {e}")
                p_user, p_password = None, None
            if p_user:
                if p_password:
                    pwd_text = p_password
                    pwd_note_text = (
                        "This is a temporary password — please change your password after logging in "
                        "under Account & Security."
                    )
                    pwd_html = f'<code style="background: #e2e8f0; padding: 2px 6px; border-radius: 3px; font-weight: bold;">{escape(p_password)}</code>'
                    pwd_note_html = (
                        'Log in with your username/email and temporary password to view your event pass and schedule. '
                        '<strong>For your security, please change your temporary password after signing in</strong> under <strong>Account &amp; Security</strong>.'
                    )
                else:
                    pwd_text = "(use your existing account password)"
                    pwd_note_text = "Log in with your existing account password to view your event pass and schedule."
                    pwd_html = '<span style="color: #475569; font-style: italic;">Use your existing account password</span>'
                    pwd_note_html = (
                        'Log in with your username/email and existing password to view your event pass, schedule, and workshop details.'
                    )
                portal_text = (
                    f"Your Participant Portal:\n"
                    f"- Login URL: {portal_url}\n"
                    f"- Username: {p_user.username}\n"
                    f"- Password: {pwd_text}\n\n"
                    f"{pwd_note_text}\n\n"
                )
                portal_html = f"""
              <div style="background-color: #fffbeb; border: 2px solid #16213e; border-left: 5px solid #FFB800; padding: 16px 20px; margin: 18px 0; font-size: 14px; color: #16213e; line-height: 1.6;">
                <p style="margin: 0 0 8px 0; font-weight: bold; text-transform: uppercase; font-size: 12px; color: #64748b; letter-spacing: 0.5px;">Your Participant Portal</p>
                <p style="margin: 0 0 6px 0;"><strong>Login URL:</strong> <a href="{portal_url}" style="color: #0284c7; font-weight: bold;">{portal_url}</a></p>
                <p style="margin: 0 0 6px 0;"><strong>Username:</strong> <code style="background: #e2e8f0; padding: 2px 6px; border-radius: 3px; font-weight: bold;">{escape(p_user.username)}</code></p>
                <p style="margin: 0 0 14px 0;"><strong>Password:</strong> {pwd_html}</p>
                <a href="{portal_url}" style="display: inline-block; background-color: #FFD43B; color: #16213e; font-family: monospace; font-size: 12px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.05em; text-decoration: none; padding: 10px 16px; border: 2px solid #16213e; box-shadow: 3px 3px 0 #16213e;">
                  Log In to Participant Portal &rarr;
                </a>
              </div>
              <p style="margin: 0 0 16px 0;">{pwd_note_html}</p>"""

        if status == "approved":
            subject = f"Your application for {event_name} has been approved! 🎉"
            if is_online_event:
                meeting_line_text = (
                    f"- Meeting Link: {meeting_url}\n"
                    if meeting_url
                    else "- Meeting Link: Will be posted in your Participant Portal before the workshop starts\n"
                )
                meeting_line_html = (
                    f'<p style="margin: 6px 0 0 0;"><strong>Meeting Link:</strong> <a href="{escape(meeting_url)}" style="color: #0284c7; font-weight: bold;">{escape(meeting_url)}</a></p>'
                    if meeting_url
                    else '<p style="margin: 6px 0 0 0;"><strong>Meeting Link:</strong> Will appear in your Participant Portal before the workshop starts</p>'
                )
                closing_text = "We look forward to having you with us! Please make sure to join on time with your laptop ready."
                closing_html = "We look forward to having you with us! Please ensure you join the online session on time with your laptop ready."
                venue_label = "Format"
            else:
                meeting_line_text = ""
                meeting_line_html = ""
                closing_text = "We look forward to having you with us! Please make sure to arrive on time with your laptop."
                closing_html = "We look forward to having you with us! Please ensure you arrive on time with your laptop and charger."
                venue_label = "Venue"

            text_body = (
                f"Hi {applicant_name},\n\n"
                f"Congratulations! Your application to attend {event_name} has been APPROVED.\n\n"
                f"Workshop Details:\n"
                f"- {venue_label}: {venue_display}\n"
                f"- Date: {date_display}\n"
                f"- Time: {time_display}\n"
                f"{meeting_line_text}\n"
                f"{portal_text}"
                f"{closing_text}\n\n"
                f"Best regards,\nThe {site_name} Team\n"
                f"{site_url}\n"
            )
            html_body = f"""<!DOCTYPE html>
<html>
<body style="margin: 0; padding: 24px 12px; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #16213e;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; background-color: #ffffff; border: 3px solid #16213e; box-shadow: 6px 6px 0px #16213e;">
          <tr>
            <td style="background-color: #16213e; padding: 20px 24px;">
              <span style="color: #FFB800; font-family: monospace; font-size: 13px; font-weight: bold; text-transform: uppercase; letter-spacing: 1px;">Application Approved</span>
              <h2 style="color: #ffffff; margin: 8px 0 0 0; font-size: 20px;">You're in! 🎉</h2>
            </td>
          </tr>
          <tr>
            <td style="padding: 24px; font-size: 15px; line-height: 1.6;">
              <p style="margin: 0 0 16px 0;">Hi <strong>{escape(applicant_name)}</strong>,</p>
              <p style="margin: 0 0 16px 0;">Congratulations! Your application to attend <strong>{escape(event_name)}</strong> has been <strong>approved</strong>.</p>
              <div style="background-color: #f8fafc; border-left: 4px solid #0284c7; padding: 14px 18px; margin: 18px 0; font-size: 14px; color: #16213e; line-height: 1.6;">
                <p style="margin: 0 0 8px 0; font-weight: bold; text-transform: uppercase; font-size: 12px; color: #64748b; letter-spacing: 0.5px;">Workshop Details</p>
                <p style="margin: 0 0 6px 0;"><strong>{venue_label}:</strong> {escape(venue_display)}</p>
                <p style="margin: 0 0 6px 0;"><strong>Date:</strong> {escape(date_display)}</p>
                <p style="margin: 0;"><strong>Time:</strong> {escape(time_display)}</p>{meeting_line_html}
              </div>{portal_html}
              <p style="margin: 0 0 16px 0;">{closing_html}</p>
              <p style="margin: 0;">Warm regards,<br><strong>The {site_name} Team</strong></p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""
        else:
            subject = f"Update regarding your application for {event_name}"
            text_body = (
                f"Hi {applicant_name},\n\n"
                f"Thank you for applying to attend {event_name}.\n\n"
                f"Due to venue capacity constraints, we are unfortunately unable to offer you a seat for this edition.\n\n"
                f"We encourage you to stay connected and apply for future editions or explore our online tutorials.\n\n"
                f"Best regards,\nThe {site_name} Team\n"
                f"{site_url}\n"
            )
            html_body = f"""<!DOCTYPE html>
<html>
<body style="margin: 0; padding: 24px 12px; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #16213e;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; background-color: #ffffff; border: 3px solid #16213e; box-shadow: 6px 6px 0px #16213e;">
          <tr>
            <td style="background-color: #16213e; padding: 20px 24px;">
              <span style="color: #FFB800; font-family: monospace; font-size: 13px; font-weight: bold; text-transform: uppercase; letter-spacing: 1px;">Application Update</span>
              <h2 style="color: #ffffff; margin: 8px 0 0 0; font-size: 20px;">{escape(event_name)}</h2>
            </td>
          </tr>
          <tr>
            <td style="padding: 24px; font-size: 15px; line-height: 1.6;">
              <p style="margin: 0 0 16px 0;">Hi <strong>{escape(applicant_name)}</strong>,</p>
              <p style="margin: 0 0 16px 0;">Thank you for your interest and for taking the time to apply for <strong>{escape(event_name)}</strong>.</p>
              <p style="margin: 0 0 16px 0;">Due to venue capacity constraints, we are unfortunately unable to offer you a seat for this session.</p>
              <p style="margin: 0 0 16px 0;">Please stay tuned for upcoming workshops and feel free to explore our open tutorials.</p>
              <p style="margin: 0;">Warm regards,<br><strong>The {site_name} Team</strong></p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

        if not is_email_sending_enabled():
            logger.info(f"Outbound emails disabled via EMAIL_ENABLED=False. Skipping EventApplication {status} email to {applicant_email}.")
            if sync:
                raise RuntimeError("EMAIL_ENABLED is set to False in environment variables.")
            return

        def _send():
            send_resend_email(
                subject=subject,
                message=text_body,
                from_email=from_email,
                recipient_list=[applicant_email],
                html_message=html_body,
            )
            logger.info(f"EventApplication {status} email sent to {applicant_email}")

        if sync:
            _send()
            return

        def _send_async():
            try:
                _send()
            except Exception as e:
                logger.error(f"Failed to send EventApplication {status} email to {applicant_email}: {e}")

        threading.Thread(target=_send_async, daemon=True).start()

    def clean(self):
        super().clean()
        if self.event_id and self.email:
            from applications.participants import is_event_organizer
            if is_event_organizer(self.event, email=self.email):
                from django.core.exceptions import ValidationError
                raise ValidationError({
                    "email": "Organizers and co-organizers cannot apply as participants for their own event."
                })
        if self.pk:
            old_status = EventApplication.objects.filter(pk=self.pk).values_list("status", flat=True).first()
            if old_status in ("approved", "rejected") and self.status != old_status:
                from django.core.exceptions import ValidationError
                raise ValidationError({
                    "status": f"Application status has already been finalized as '{old_status}'. It cannot be changed again."
                })

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        old_status = None
        if not is_new:
            old_status = EventApplication.objects.filter(pk=self.pk).values_list("status", flat=True).first()
            if old_status in ("approved", "rejected") and self.status != old_status:
                # Lock status once approved or rejected: prevent altering finalized status
                self.status = old_status

        super().save(*args, **kwargs)

        if not is_new and old_status != self.status and self.status in ("approved", "rejected"):
            self.send_status_email()



# ─────────────────────────────────────────────
#  FORM  (Application form for an event)
# ─────────────────────────────────────────────

class Form(models.Model):
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name="application_forms",
        help_text="The event this application form belongs to.",
    )
    text_header = models.CharField(max_length=500, blank=True, help_text="The main heading for the application form.")
    text_description = models.TextField(blank=True, help_text="Detailed description or instructions for the applicants.")
    hero_image = models.ImageField(
        upload_to="forms/heroes/", 
        blank=True, 
        null=True,
        help_text="Optional banner image displayed at the top of the form."
    )
    confirmation_mail = models.TextField(blank=True, help_text="Email text sent to the applicant after submission.")
    is_open = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Form"
        verbose_name_plural = "Forms"

    def __str__(self):
        return f"Form for {self.event.title}"

    def resequence_questions(self):
        """Ensure First Name (#1), Last Name (#2), Other Names (#3, optional), and Email Address (#4) appear first, and custom questions are #5, #6, ... sequentially."""
        if not self.pk:
            return

        qs = list(self.questions.all().order_by("id"))

        # Locate or migrate legacy "Full Name" -> "First Name"
        first_q = next(
            (q for q in qs if (q.title or "").strip().lower() in ("first name", "your first name")),
            None,
        )
        if first_q is None:
            legacy_name_q = next(
                (q for q in qs if (q.title or "").strip().lower() in ("full name", "your name", "name")),
                None,
            )
            if legacy_name_q is not None:
                Question.objects.filter(pk=legacy_name_q.pk).update(
                    title="First Name", question_type="text", is_required=True, order=1
                )
                legacy_name_q.title = "First Name"
                legacy_name_q.question_type = "text"
                legacy_name_q.is_required = True
                legacy_name_q.order = 1
                first_q = legacy_name_q

        last_q = next(
            (q for q in qs if q != first_q and (q.title or "").strip().lower() in ("last name", "surname", "your last name")),
            None,
        )

        other_q = next(
            (
                q for q in qs
                if q not in (first_q, last_q)
                and (q.title or "").strip().lower() in ("other names", "other name", "middle name")
            ),
            None,
        )

        email_q = next(
            (q for q in qs if q not in (first_q, last_q, other_q) and (q.title or "").strip().lower() == "email address"),
            None,
        )
        if email_q is None:
            email_q = next(
                (q for q in qs if q not in (first_q, last_q, other_q) and q.question_type == "email"),
                None,
            )

        if first_q is None:
            first_q = Question(
                form=self,
                title="First Name",
                question_type="text",
                is_required=True,
                order=1,
            )
            first_q._skip_resequence = True
            first_q.save()
        elif first_q.order != 1 or not first_q.is_required:
            Question.objects.filter(pk=first_q.pk).update(order=1, is_required=True)
            first_q.order = 1
            first_q.is_required = True

        if last_q is None:
            last_q = Question(
                form=self,
                title="Last Name",
                question_type="text",
                is_required=True,
                order=2,
            )
            last_q._skip_resequence = True
            last_q.save()
        elif last_q.order != 2 or not last_q.is_required:
            Question.objects.filter(pk=last_q.pk).update(order=2, is_required=True)
            last_q.order = 2
            last_q.is_required = True

        if other_q is None:
            other_q = Question(
                form=self,
                title="Other Names",
                question_type="text",
                is_required=False,
                order=3,
            )
            other_q._skip_resequence = True
            other_q.save()
        elif other_q.order != 3 or other_q.is_required:
            Question.objects.filter(pk=other_q.pk).update(order=3, is_required=False)
            other_q.order = 3
            other_q.is_required = False

        if email_q is None:
            email_q = Question(
                form=self,
                title="Email Address",
                question_type="email",
                is_required=True,
                order=4,
            )
            email_q._skip_resequence = True
            email_q.save()
        elif email_q.order != 4 or not email_q.is_required or email_q.question_type != "email":
            Question.objects.filter(pk=email_q.pk).update(order=4, is_required=True, question_type="email")
            email_q.order = 4
            email_q.is_required = True

        builtin_pks = {first_q.pk, last_q.pk, other_q.pk, email_q.pk}
        custom_qs = [q for q in qs if q.pk not in builtin_pks]
        custom_qs.sort(key=lambda q: (q.order if q.order >= 5 else 9999, q.pk))

        for idx, cq in enumerate(custom_qs, start=5):
            if cq.order != idx:
                Question.objects.filter(pk=cq.pk).update(order=idx)
                cq.order = idx

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        super().save(*args, **kwargs)
        if is_new:
            default_questions = (
                # Built-in identity fields (#1–#4, locked; Other Names is optional)
                ("First Name", "text", "", "", True, 1),
                ("Last Name", "text", "", "", True, 2),
                ("Other Names", "text", "", "", False, 3),
                ("Email Address", "email", "", "", True, 4),
                # Default workshop questions (#5–#14, editable/deletable by admins)
                ("Your phone number", "text", "Include your country prefix", "", True, 5),
                ("Where are you from?", "text", "City, Country", "", True, 6),
                ("How old are you?", "number", "", "", False, 7),
                (
                    "Which operating system do you use?",
                    "choices",
                    "",
                    "macOS\nWindows\nLinux",
                    True,
                    8,
                ),
                (
                    "What is your current level of experience with programming?",
                    "choices",
                    "",
                    (
                        "I'm a total beginner, I don't know anything about it\n"
                        "I've tried some HTML or CSS before\n"
                        "I've tried some JavaScript before\n"
                        "I've done a few lessons of Python\n"
                        "I've built a website before\n"
                        "I work as a programmer"
                    ),
                    True,
                    9,
                ),
                (
                    "If you checked anything other than beginner, could you tell us a bit more about your programming knowledge?",
                    "paragraph",
                    "",
                    "",
                    False,
                    10,
                ),
                (
                    "What is your current occupation?",
                    "paragraph",
                    "What is your current job? Are you a student?",
                    "",
                    True,
                    11,
                ),
                (
                    "Why do you want to attend the workshop?",
                    "paragraph",
                    "Tell us about your motivations and aspirations.",
                    "",
                    True,
                    12,
                ),
                (
                    "How are you planning to share what you've learnt with others?",
                    "paragraph",
                    (
                        "Python Weekend is a volunteer-run organisation and we look for people who are active "
                        "and can help us grow the community — by organising an event in your city, talking about "
                        "Python Weekend at local meetups, writing a blog, or simply teaching your friends."
                    ),
                    "",
                    False,
                    13,
                ),
                (
                    "How did you hear about Python Weekend?",
                    "choices",
                    "",
                    "Facebook\nTwitter / X\nInstagram\nLinkedIn\nFrom a friend\nLocal tech community\nOther",
                    False,
                    14,
                ),
            )
            for q_title, q_type, q_help, q_choices, q_req, q_order in default_questions:
                q = Question(
                    form=self,
                    title=q_title,
                    question_type=q_type,
                    help_text=q_help,
                    choices=q_choices,
                    is_required=q_req,
                    order=q_order,
                )
                q._skip_resequence = True
                q.save()


QUESTION_TYPE_CHOICES = [
    ("text",        "Text (short answer)"),
    ("paragraph",   "Paragraph (long answer)"),
    ("choices",     "Multiple choice"),
    ("email",       "Email"),
    ("url",         "URL"),
    ("number",      "Number"),
]


class Question(models.Model):
    form = models.ForeignKey(
        Form,
        on_delete=models.CASCADE,
        related_name="questions",
    )
    title = models.CharField(max_length=500, help_text="The question being asked (e.g. 'What is your current occupation?').")
    help_text = models.CharField(max_length=500, blank=True, help_text="Additional instructions or context for the applicant.")
    question_type = models.CharField(
        max_length=20,
        choices=QUESTION_TYPE_CHOICES,
        default="text",
        help_text="Determines the input type shown to the applicant."
    )
    choices = models.TextField(blank=True, help_text="Only used if question type is 'Multiple choice'. Enter each option on a new line.")
    is_required = models.BooleanField(default=True, help_text="If checked, the applicant must answer this question.")
    order = models.PositiveSmallIntegerField(default=0, help_text="Automatically assigned sequential question number.")

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "Question"
        verbose_name_plural = "Questions"

    def __str__(self):
        return self.title

    @property
    def is_builtin_first_name(self):
        return (self.title or "").strip().lower() in ("first name", "your first name", "full name", "your name", "name") and self.order in (0, 1)

    @property
    def is_builtin_last_name(self):
        return (self.title or "").strip().lower() in ("last name", "surname", "your last name") and self.order in (0, 1, 2)

    @property
    def is_builtin_other_names(self):
        return (self.title or "").strip().lower() in ("other names", "other name", "middle name") and self.order in (0, 1, 2, 3)

    @property
    def is_builtin_name(self):
        return self.is_builtin_first_name or self.is_builtin_last_name or self.is_builtin_other_names

    @property
    def is_builtin_email(self):
        t = (self.title or "").strip().lower()
        return (t in ("email address", "email", "your email") or self.question_type == "email") and self.order in (0, 1, 2, 3, 4)

    @property
    def is_builtin(self):
        return self.is_builtin_first_name or self.is_builtin_last_name or self.is_builtin_other_names or self.is_builtin_email

    def save(self, *args, **kwargs):
        skip_reseq = getattr(self, "_skip_resequence", False)
        if not skip_reseq and self.pk is None and (self.title or "").strip().lower() not in ("first name", "last name", "other names", "email address"):
            if not self.order or self.order < 5:
                self.order = 9999
        super().save(*args, **kwargs)
        if not skip_reseq and self.form_id:
            self.form.resequence_questions()
            refreshed_order = Question.objects.filter(pk=self.pk).values_list("order", flat=True).first()
            if refreshed_order is not None:
                self.order = refreshed_order

    def delete(self, *args, **kwargs):
        parent_form = self.form if self.form_id else None
        res = super().delete(*args, **kwargs)
        if parent_form and parent_form.pk:
            parent_form.resequence_questions()
        return res


class Answer(models.Model):
    application = models.ForeignKey(
        EventApplication,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="answers",
    )
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="answers",
    )
    applicant_email = models.EmailField()
    answer = models.TextField(blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)


    class Meta:
        ordering = ["-submitted_at"]
        verbose_name = "Answer"
        verbose_name_plural = "Answers"

    def __str__(self):
        return f"Answer to '{self.question.title}' by {self.applicant_email}"


WORKSHOP_TYPE_CHOICES = [
    ("remote", "Remote"),
    ("in_person", "In-Person"),
]


class OrganizerApplication(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    lead_first_name = models.CharField(max_length=200)
    lead_last_name = models.CharField(max_length=200, blank=True)
    lead_email = models.EmailField()
    team_members = models.JSONField(default=list, blank=True)

    prerequisites_confirmed = models.BooleanField(default=False)

    workshop_type = models.CharField(
        max_length=20,
        choices=WORKSHOP_TYPE_CHOICES,
        default="in_person",
    )
    expected_attendees = models.PositiveIntegerField(
        default=50,
        help_text="Expected number of attendees the organizer plans to host."
    )

    commitment_signed = models.BooleanField(default=False)

    has_organized_before = models.BooleanField(default=False)
    previous_event = models.ForeignKey(
        Event,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="returning_organizers",
    )
    target_country = models.CharField(max_length=200, blank=True, help_text="Target country for new organizers")
    target_state = models.CharField(max_length=200, blank=True, help_text="Target state/region for new organizers")

    proposed_date = models.DateField(null=True, blank=True, help_text="Proposed date for the workshop.")
    proposed_venue = models.CharField(
        max_length=300,
        blank=True,
        default="",
        help_text="Proposed physical venue or online platform for the workshop.",
    )
    proposed_partners = models.TextField(
        blank=True,
        default="",
        help_text="Proposed community or institutional partners.",
    )
    proposed_sponsors = models.TextField(
        blank=True,
        default="",
        help_text="Proposed local or corporate sponsors.",
    )
    proposed_coaches_volunteers = models.TextField(
        blank=True,
        default="",
        verbose_name="Proposed coaches / volunteers",
        help_text="Proposed coaches, mentors, or volunteers.",
    )

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-submitted_at"]
        verbose_name = "Organizer application"
        verbose_name_plural = "Organizer applications"

    def __str__(self):
        return f"{self.lead_first_name} {self.lead_last_name} ({self.get_status_display()})"

    def clean(self):
        super().clean()
        if self.pk:
            old_status = OrganizerApplication.objects.filter(pk=self.pk).values_list("status", flat=True).first()
            if old_status in ("approved", "rejected") and self.status != old_status:
                from django.core.exceptions import ValidationError
                raise ValidationError({
                    "status": f"Organizer application status has already been finalized as '{old_status}'. It cannot be changed again."
                })

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        old_status = None
        if not is_new:
            old_status = OrganizerApplication.objects.filter(pk=self.pk).values_list("status", flat=True).first()
            if old_status in ("approved", "rejected") and self.status != old_status:
                # Lock status once approved or rejected: prevent altering finalized status
                self.status = old_status

        super().save(*args, **kwargs)

        if not is_new and old_status != self.status:
            if self.status == "approved":
                self._handle_approval()
            elif self.status == "rejected":
                self._handle_rejection()

    def _get_all_applicants(self):
        people = [
            {
                "first_name": self.lead_first_name,
                "last_name": self.lead_last_name,
                "email": self.lead_email
            }
        ]
        if isinstance(self.team_members, list):
            for member in self.team_members:
                if isinstance(member, dict) and member.get("email"):
                    people.append({
                        "first_name": member.get("first_name", ""),
                        "last_name": member.get("last_name", ""),
                        "email": member.get("email", "")
                    })
        return people

    def _handle_approval(self):
        import logging
        import random
        import re
        import threading
        from django.contrib.auth.models import User, Group, Permission
        from django.contrib.contenttypes.models import ContentType
        from django.utils.html import escape
        from core.utils import send_resend_email
        from content.models import EventCoach, EventSponsor, EventPartner, EventPhoto
        from tutorials.models import Tutorial
        from coach.models import Coach
        from sponsors.models import Sponsor
        from partners.models import Partner

        logger = logging.getLogger(__name__)

        # Ensure "Organizers" group exists with permissions to specified models only
        organizer_group, _ = Group.objects.get_or_create(name="Organizers")
        models_to_grant = [
            Coach, Event, EventCoach, EventSponsor, EventPartner, EventPhoto,
            Tutorial, Sponsor, Partner, Form, Question, Answer, EventApplication
        ]
        perms = []
        for model_cls in models_to_grant:
            try:
                ct = ContentType.objects.get_for_model(model_cls)
                perms.extend(Permission.objects.filter(content_type=ct))
            except Exception as e:
                logger.warning(f"Could not load permissions for {model_cls}: {e}")
        organizer_group.permissions.set(perms)

        lead_email = (self.lead_email or "").strip()
        if not lead_email or "@" not in lead_email:
            return

        lead_first = (self.lead_first_name or "").strip()
        lead_last = (self.lead_last_name or "").strip()
        lead_full_name = f"{lead_first} {lead_last}".strip() or lead_email

        site_name = getattr(settings, "SITE_NAME", "Python Weekend")
        site_url = getattr(settings, "SITE_URL", "https://pythonweekend.org").rstrip("/")
        from_email = settings.DEFAULT_FROM_EMAIL

        # Provision / promote backend Admin account ONLY for the Lead Organizer
        pwd = f"admin{random.randint(1000, 9999)}"
        is_existing = False
        lead_user = User.objects.filter(email__iexact=lead_email).first()
        if not lead_user:
            cleaned_first = re.sub(r'[^a-zA-Z]', '', lead_first).title() or "Organizer"
            while True:
                candidate_username = f"{cleaned_first}{random.randint(100, 999)}"
                if not User.objects.filter(username=candidate_username).exists():
                    username = candidate_username
                    break

            lead_user = User.objects.create_user(
                username=username,
                email=lead_email,
                password=pwd,
                first_name=lead_first,
                last_name=lead_last,
                is_staff=True,
                is_superuser=False,
            )
        else:
            is_existing = True
            lead_user.is_staff = True
            # Preserve existing superuser status & password for returning users/admins
            if lead_first and not lead_user.first_name:
                lead_user.first_name = lead_first
            if lead_last and not lead_user.last_name:
                lead_user.last_name = lead_last
            lead_user.save()

        lead_user.groups.add(organizer_group)

        lead_cred = {
            "user": lead_user,
            "email": lead_email,
            "first_name": lead_first or lead_user.username,
            "username": lead_user.username,
            "password": pwd if not is_existing else None,
            "is_existing": is_existing,
        }

        # Collect co-organizers for approval notice emails ONLY (no backend accounts created)
        co_organizer_recipients = []
        seen_emails = {lead_email.lower()}
        if isinstance(self.team_members, list):
            for member in self.team_members:
                if not isinstance(member, dict):
                    continue
                m_email = (member.get("email") or "").strip()
                if not m_email or "@" not in m_email or m_email.lower() in seen_emails:
                    continue
                seen_emails.add(m_email.lower())
                co_organizer_recipients.append({
                    "email": m_email,
                    "first_name": (member.get("first_name") or "").strip() or "there",
                })

        # Setup event draft owned solely by the Lead Organizer
        prev_ev = self.previous_event
        t_country = (self.target_country or (prev_ev.country if prev_ev else "")).strip()
        t_state = (self.target_state or (prev_ev.city if prev_ev else "")).strip()

        loc_label = t_state or t_country
        if not loc_label and prev_ev and prev_ev.title:
            loc_label = prev_ev.title.replace("Python Weekend - ", "").strip()
        if not loc_label:
            loc_label = lead_user.first_name or "Workshop"

        event_title = f"Python Weekend - {loc_label}"
        base_slug = slugify(f"python-weekend-{loc_label}") or "python-weekend"
        event_slug = base_slug
        slug_cnt = 2
        while Event.objects.filter(slug=event_slug).exists():
            event_slug = f"{base_slug}-{slug_cnt}"
            slug_cnt += 1

        loc_str = f"{t_state}, {t_country}".strip(", ") or (prev_ev.location if prev_ev else "To be announced")

        event = Event.objects.create(
            title=event_title,
            slug=event_slug,
            workshop_type=self.workshop_type if self.workshop_type in ("in_person", "remote") else "in_person",
            start_date=timezone.now() + timezone.timedelta(days=60),
            end_date=timezone.now() + timezone.timedelta(days=62),
            location="" if self.workshop_type == "remote" else loc_str,
            venue_name="",
            city=t_state or (prev_ev.city if prev_ev else ("Online" if self.workshop_type == "remote" else "TBA")),
            country=t_country or "",
            owner=lead_user,
            expected_attendees=self.expected_attendees,
            published=False,
        )

        # Dispatch personalized approval emails in a background thread
        edit_draft_url = f"{site_url}/admin/content/event/{event.pk}/change/"
        preview_draft_url = f"{site_url}{event.get_preview_url()}"

        def _send_approval_emails():
            # 1. Lead Organizer email (with Admin credentials / login details)
            role_label = "Lead Organizer"
            is_returning = lead_cred.get("is_existing", False)
            subject = f"Your {site_name} Organizer Application has been Approved! 🎉"

            if is_returning:
                text_body = (
                    f"Hi {lead_cred['first_name']},\n\n"
                    f"Congratulations! Your application to organize a {site_name} workshop has been approved.\n"
                    f"A new workshop draft has been created and linked to your existing organizer account ({role_label}).\n\n"
                    f"Your Admin Login Details:\n"
                    f"Login URL: {site_url}/admin/\n"
                    f"Username: {lead_cred['username']}\n"
                    f"Password: (Use your existing account password)\n\n"
                    f"Quick Links for Your Draft Event:\n"
                    f"Edit your draft: {edit_draft_url}\n"
                    f"Preview your event page: {preview_draft_url}\n\n"
                    f"Please log in to your admin portal to begin managing your workshop draft, review applications, and coordinate details.\n\n"
                    f"Best regards,\nThe {site_name} Team\n"
                    f"{site_url}\n"
                )
                login_box_html = f"""
                <p style="margin: 0 0 8px 0; font-weight: bold; text-transform: uppercase; font-size: 12px; color: #64748b;">Your Admin Login Details</p>
                <p style="margin: 0 0 4px 0;"><strong>Login URL:</strong> <a href="{site_url}/admin/" style="color: #0284c7;">{site_url}/admin/</a></p>
                <p style="margin: 0 0 4px 0;"><strong>Username:</strong> <code style="background: #e2e8f0; padding: 2px 6px; border-radius: 3px; font-weight: bold;">{escape(lead_cred['username'])}</code></p>
                <p style="margin: 0 0 10px 0;"><strong>Password:</strong> <span style="color: #475569; font-style: italic;">Use your existing account password</span></p>
                <p style="margin: 0 0 4px 0;"><strong>Edit Draft Event:</strong> <a href="{edit_draft_url}" style="color: #0284c7;">{edit_draft_url}</a></p>
                <p style="margin: 0;"><strong>Preview Event Page:</strong> <a href="{preview_draft_url}" style="color: #0284c7;">{preview_draft_url}</a></p>"""
                password_notice_html = ""
                headline_text = f"Welcome Back, {escape(role_label)}! 🎉"
                intro_text = f"Congratulations! Your application to organize a <strong>{site_name}</strong> workshop has been approved. Your existing organizer account has been linked to your new event draft as a <strong>{escape(role_label)}</strong>."
            else:
                text_body = (
                    f"Hi {lead_cred['first_name']},\n\n"
                    f"Congratulations! Your application to organize a {site_name} workshop has been approved.\n"
                    f"You have been granted backend access as the {role_label}.\n\n"
                    f"Your Admin Login Credentials:\n"
                    f"Login URL: {site_url}/admin/\n"
                    f"Username: {lead_cred['username']}\n"
                    f"Password: {lead_cred['password']}\n\n"
                    f"Quick Links for Your Draft Event:\n"
                    f"Edit your draft: {edit_draft_url}\n"
                    f"Preview your event page: {preview_draft_url}\n\n"
                    f"Important: This is a temporary password — please log in and change your password immediately "
                    f"(click 'Change Password' in the top-right corner of the Admin dashboard, or visit {site_url}/admin/password_change/).\n\n"
                    f"Please log in to manage your event, view attendee applications, and coordinate with your team.\n\n"
                    f"Best regards,\nThe {site_name} Team\n"
                    f"{site_url}\n"
                )
                login_box_html = f"""
                <p style="margin: 0 0 8px 0; font-weight: bold; text-transform: uppercase; font-size: 12px; color: #64748b;">Your Admin Login Details</p>
                <p style="margin: 0 0 4px 0;"><strong>Login URL:</strong> <a href="{site_url}/admin/" style="color: #0284c7;">{site_url}/admin/</a></p>
                <p style="margin: 0 0 4px 0;"><strong>Username:</strong> <code style="background: #e2e8f0; padding: 2px 6px; border-radius: 3px; font-weight: bold;">{escape(lead_cred['username'])}</code></p>
                <p style="margin: 0 0 10px 0;"><strong>Password:</strong> <code style="background: #e2e8f0; padding: 2px 6px; border-radius: 3px; font-weight: bold;">{escape(lead_cred['password'])}</code></p>
                <p style="margin: 0 0 4px 0;"><strong>Edit Draft Event:</strong> <a href="{edit_draft_url}" style="color: #0284c7;">{edit_draft_url}</a></p>
                <p style="margin: 0;"><strong>Preview Event Page:</strong> <a href="{preview_draft_url}" style="color: #0284c7;">{preview_draft_url}</a></p>"""
                password_notice_html = f"""
              <div style="background-color: #fffbeb; border: 1.5px solid #f59e0b; border-left: 4px solid #f59e0b; padding: 12px 16px; margin: 16px 0; font-size: 14px; color: #78350f; line-height: 1.55;">
                <strong>Security Reminder:</strong> This is a temporary password — <strong>please log in and change your password immediately</strong> using the <a href="{site_url}/admin/password_change/" style="color: #0284c7; font-weight: bold;">Change Password</a> link in the top-right corner of your Admin dashboard.
              </div>"""
                headline_text = f"Welcome, {escape(role_label)}! 🎉"
                intro_text = f"Congratulations! Your application to organize a <strong>{site_name}</strong> workshop has been approved. You have been granted backend access as the <strong>{escape(role_label)}</strong>."

            html_body = f"""<!DOCTYPE html>
<html>
<body style="margin: 0; padding: 24px 12px; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #16213e;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; background-color: #ffffff; border: 3px solid #16213e; box-shadow: 6px 6px 0px #16213e;">
          <tr>
            <td style="background-color: #16213e; padding: 24px 28px;">
              <span style="background-color: #0284c7; color: #ffffff; font-family: monospace; font-size: 11px; font-weight: bold; letter-spacing: 1.5px; text-transform: uppercase; padding: 4px 8px; border: 1.5px solid #16213e;">
                Application Approved
              </span>
              <h1 style="color: #ffffff; margin: 12px 0 0 0; font-size: 22px; font-weight: 800;">{headline_text}</h1>
            </td>
          </tr>
          <tr>
            <td style="padding: 28px; font-size: 15px; line-height: 1.6; color: #16213e;">
              <p style="margin: 0 0 16px 0;">Hi <strong>{escape(lead_cred['first_name'])}</strong>,</p>
              <p style="margin: 0 0 16px 0;">{intro_text}</p>
              <div style="background-color: #f8fafc; border-left: 4px solid #0284c7; padding: 16px 20px; margin: 20px 0; font-size: 14px; color: #16213e;">
{login_box_html}
              </div>{password_notice_html}
              <p style="margin: 16px 0 0 0;">Please log in to manage your workshop, review applicant responses, and coordinate with your team.</p>
              <p style="margin: 16px 0 0 0;">Warm regards,<br><strong>The {site_name} Team</strong></p>
            </td>
          </tr>
          <tr>
            <td style="background-color: #f8fafc; padding: 16px 28px; border-top: 2px solid #e2e8f0; font-size: 12px; color: #64748b;">
              Need help? Reply to this email or visit <a href="{site_url}" style="color: #0284c7; font-weight: bold;">{site_url}</a>.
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
                    message=text_body,
                    from_email=from_email,
                    recipient_list=[lead_cred["email"]],
                    html_message=html_body,
                )
                logger.info(f"Approval email with credentials sent to lead organizer {lead_cred['email']}")
            except Exception as e:
                logger.error(f"Failed to send approval email to lead organizer {lead_cred['email']}: {e}")

            # 2. Co-Organizer approval notice emails (no backend credentials issued)
            for co in co_organizer_recipients:
                co_subject = f"Your {site_name} Workshop Application has been Approved! 🎉"
                co_text = (
                    f"Hi {co['first_name']},\n\n"
                    f"Congratulations! Your team's application to organize {event.title} on {site_name} has been approved!\n\n"
                    f"Backend access has been given to the Lead Organizer of this event ({lead_full_name} — {lead_email}) "
                    f"to manage the workshop details, application forms, and attendee reviews in the {site_name} dashboard.\n\n"
                    f"Please coordinate directly with {lead_full_name} ({lead_email}) as your team prepares for the workshop.\n\n"
                    f"Best regards,\nThe {site_name} Team\n"
                    f"{site_url}\n"
                )
                co_html = f"""<!DOCTYPE html>
<html>
<body style="margin: 0; padding: 24px 12px; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #16213e;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; background-color: #ffffff; border: 3px solid #16213e; box-shadow: 6px 6px 0px #16213e;">
          <tr>
            <td style="background-color: #16213e; padding: 24px 28px;">
              <span style="background-color: #0284c7; color: #ffffff; font-family: monospace; font-size: 11px; font-weight: bold; letter-spacing: 1.5px; text-transform: uppercase; padding: 4px 8px; border: 1.5px solid #16213e;">
                Workshop Approved
              </span>
              <h1 style="color: #ffffff; margin: 12px 0 0 0; font-size: 22px; font-weight: 800;">Welcome, Co-Organizer! 🎉</h1>
            </td>
          </tr>
          <tr>
            <td style="padding: 28px; font-size: 15px; line-height: 1.6; color: #16213e;">
              <p style="margin: 0 0 16px 0;">Hi <strong>{escape(co['first_name'])}</strong>,</p>
              <p style="margin: 0 0 16px 0;">Congratulations! Your team's application to organize <strong>{escape(event.title)}</strong> on <strong>{site_name}</strong> has been approved.</p>
              <div style="background-color: #f8fafc; border-left: 4px solid #0284c7; padding: 16px 20px; margin: 20px 0; font-size: 14px; color: #16213e; line-height: 1.6;">
                <p style="margin: 0 0 8px 0; font-weight: bold; text-transform: uppercase; font-size: 12px; color: #64748b;">Event Management Access</p>
                <p style="margin: 0;">Backend access has been given to the Lead Organizer of this event (<strong>{escape(lead_full_name)}</strong> &mdash; <a href="mailto:{escape(lead_email)}" style="color: #0284c7; font-weight: bold;">{escape(lead_email)}</a>) to manage the workshop details, application forms, and attendee reviews.</p>
              </div>
              <p style="margin: 16px 0 0 0;">Please coordinate directly with your Lead Organizer as you plan and prepare for the workshop.</p>
              <p style="margin: 16px 0 0 0;">Warm regards,<br><strong>The {site_name} Team</strong></p>
            </td>
          </tr>
          <tr>
            <td style="background-color: #f8fafc; padding: 16px 28px; border-top: 2px solid #e2e8f0; font-size: 12px; color: #64748b;">
              Need help? Reply to this email or visit <a href="{site_url}" style="color: #0284c7; font-weight: bold;">{site_url}</a>.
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
                        subject=co_subject,
                        message=co_text,
                        from_email=from_email,
                        recipient_list=[co["email"]],
                        html_message=co_html,
                    )
                    logger.info(f"Co-organizer approval notice sent to {co['email']}")
                except Exception as e:
                    logger.error(f"Failed to send co-organizer approval notice to {co['email']}: {e}")

        threading.Thread(target=_send_approval_emails, daemon=True).start()

    def _handle_rejection(self):
        import logging
        import threading
        from django.utils.html import escape
        from core.utils import send_resend_email

        logger = logging.getLogger(__name__)
        people = self._get_all_applicants()
        site_name = getattr(settings, "SITE_NAME", "Python Weekend")
        site_url = getattr(settings, "SITE_URL", "https://pythonweekend.org").rstrip("/")
        from_email = settings.DEFAULT_FROM_EMAIL

        def _send_rejection_emails():
            for person in people:
                email = person["email"].strip()
                if not email or "@" not in email:
                    continue
                first_name = person["first_name"].strip() or "Applicant"

                subject = f"Update regarding your {site_name} Organizer Application"
                text_body = (
                    f"Hi {first_name},\n\n"
                    f"Thank you for your interest and for volunteering to organize a {site_name} workshop.\n\n"
                    f"After carefully reviewing your proposal, we regret to inform you that we are unable to approve your application "
                    f"for this event cycle. We receive applications from communities worldwide and make difficult decisions based on "
                    f"regional capacity and mentor support resources.\n\n"
                    f"We deeply appreciate your passion for Python and encourage you to stay involved in our community.\n\n"
                    f"Warm regards,\nThe {site_name} Team\n"
                    f"{site_url}\n"
                )
                html_body = f"""<!DOCTYPE html>
<html>
<body style="margin: 0; padding: 24px 12px; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #16213e;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; background-color: #ffffff; border: 3px solid #16213e; box-shadow: 6px 6px 0px #16213e;">
          <tr>
            <td style="background-color: #16213e; padding: 24px 28px;">
              <span style="background-color: #64748b; color: #ffffff; font-family: monospace; font-size: 11px; font-weight: bold; letter-spacing: 1.5px; text-transform: uppercase; padding: 4px 8px;">
                Application Update
              </span>
              <h1 style="color: #ffffff; margin: 12px 0 0 0; font-size: 22px; font-weight: 800;">Organizer Application Update</h1>
            </td>
          </tr>
          <tr>
            <td style="padding: 28px; font-size: 15px; line-height: 1.6; color: #16213e;">
              <p style="margin: 0 0 16px 0;">Hi <strong>{escape(first_name)}</strong>,</p>
              <p style="margin: 0 0 16px 0;">Thank you for your interest in organizing a <strong>{site_name}</strong> workshop.</p>
              <p style="margin: 0 0 16px 0;">After carefully reviewing your proposal, we regret to inform you that we are unable to approve your application at this time.</p>
              <p style="margin: 16px 0 0 0;">We truly appreciate your support for the community and wish you the best.</p>
              <p style="margin: 16px 0 0 0;">Warm regards,<br><strong>The {site_name} Team</strong></p>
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
                        message=text_body,
                        from_email=from_email,
                        recipient_list=[email],
                        html_message=html_body,
                    )
                    logger.info(f"Rejection email sent to organizer/co-organizer {email}")
                except Exception as e:
                    logger.error(f"Failed to send rejection email to {email}: {e}")

        threading.Thread(target=_send_rejection_emails, daemon=True).start()


# ─────────────────────────────────────────────
#  PARTICIPANT PROFILE  (portal avatar)
# ─────────────────────────────────────────────

PARTICIPANT_AVATAR_MAX_BYTES = 4 * 1024 * 1024  # 4 MB
PARTICIPANT_AVATAR_ALLOWED_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def validate_participant_avatar(file_obj):
    """Validate newly uploaded participant avatar images (JPG/PNG/WebP, max 4 MB)."""
    import os
    from django.core.exceptions import ValidationError
    from django.core.files.uploadedfile import UploadedFile

    if not file_obj:
        return

    name = getattr(file_obj, "name", "") or ""
    ext = os.path.splitext(name)[1].lower()
    if ext and ext not in PARTICIPANT_AVATAR_ALLOWED_EXTS:
        raise ValidationError("Please upload a JPG, PNG, or WebP image.")

    raw_file = getattr(file_obj, "file", file_obj)
    if isinstance(raw_file, UploadedFile) or isinstance(file_obj, UploadedFile):
        size = getattr(file_obj, "size", 0) or 0
        if size > PARTICIPANT_AVATAR_MAX_BYTES:
            raise ValidationError("Profile photo must be 4 MB or smaller.")


class ParticipantProfile(models.Model):
    """Stores portal-specific participant profile data such as an uploaded avatar."""
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="participant_profile",
    )
    avatar = models.ImageField(
        upload_to="participants/avatars/",
        blank=True,
        null=True,
        validators=[validate_participant_avatar],
        help_text="Profile photo (JPG, PNG, or WebP, max 4 MB).",
    )
    must_change_password = models.BooleanField(
        default=False,
        help_text="True while the participant is still using their auto-generated default password.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Participant Profile"
        verbose_name_plural = "Participant Profiles"

    def __str__(self):
        return f"Profile — {self.user.username}"


# ─────────────────────────────────────────────
#  PORTAL NOTIFICATIONS  (superadmin-managed)
# ─────────────────────────────────────────────

class PortalNotification(models.Model):
    AUDIENCE_CHOICES = [
        ("all", "All Approved Participants"),
        ("event", "Specific Event Participants"),
        ("user", "Specific Participant"),
    ]

    LEVEL_CHOICES = [
        ("info", "Info"),
        ("update", "Update"),
        ("urgent", "Important"),
    ]

    title = models.CharField(max_length=200, help_text="Short headline shown in the participant's notification list.")
    message = models.TextField(help_text="Full announcement or message body.")
    audience = models.CharField(
        max_length=20,
        choices=AUDIENCE_CHOICES,
        default="all",
        help_text="Who should see this notification in the Participant Portal.",
    )
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="portal_notifications",
        help_text="Required only when Audience is 'Specific Event Participants'.",
    )
    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="direct_portal_notifications",
        help_text="Required only when Audience is 'Specific Participant'.",
    )
    level = models.CharField(
        max_length=20,
        choices=LEVEL_CHOICES,
        default="info",
        help_text="Controls the visual accent badge on the notification card.",
    )
    action_label = models.CharField(
        max_length=80,
        blank=True,
        help_text="Optional button text inside the notification (e.g. 'Open Learning Hub').",
    )
    action_url = models.CharField(
        max_length=300,
        blank=True,
        help_text="Optional link path or URL for the action button (e.g. '/portal/resources/').",
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Uncheck to hide/archive this notification without deleting it.",
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_portal_notifications",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Portal Notification"
        verbose_name_plural = "Portal Notifications"

    def clean(self):
        from django.core.exceptions import ValidationError
        errors = {}
        if self.audience == "event" and not self.event_id:
            errors["event"] = "Please select an event when Audience is 'Specific Event Participants'."
        if self.audience == "user" and not self.recipient_id:
            errors["recipient"] = "Please select a participant when Audience is 'Specific Participant'."
        if self.action_label and not self.action_url:
            errors["action_url"] = "Please provide an Action URL if you set an Action Label."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.title} ({self.get_audience_display()})"


class PortalNotificationRead(models.Model):
    """Per-user read receipt so each participant has an independent unread badge count."""
    notification = models.ForeignKey(
        PortalNotification,
        on_delete=models.CASCADE,
        related_name="reads",
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="portal_notification_reads",
    )
    read_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("notification", "user")]
        verbose_name = "Portal Notification Read"
        verbose_name_plural = "Portal Notification Reads"

    def __str__(self):
        return f"{self.user.username} read #{self.notification_id}"



