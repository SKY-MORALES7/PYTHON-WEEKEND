from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User


# ─────────────────────────────────────────────
#  BLOG
# ─────────────────────────────────────────────

class BlogPost(models.Model):
    title = models.CharField(max_length=300)
    slug = models.SlugField(unique=True)
    excerpt = models.TextField(blank=True)
    cover_image = models.ImageField(upload_to="blog/", blank=True, null=True)
    author = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="blog_posts",
        help_text="The user account that authored/created this blog post."
    )
    published = models.BooleanField(default=False)
    published_at = models.DateTimeField(default=timezone.now)
    notify_subscribers = models.BooleanField(
        default=True,
        help_text="Automatically email active newsletter subscribers when this post is first published.",
    )
    newsletter_notified_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Timestamp when active newsletter subscribers were notified about this post.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-published_at"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse("content:blog_detail", kwargs={"slug": self.slug})

    def get_email_preview(self, max_chars=300):
        """
        Return a clean 3-4 line plain-text preview for email alerts.
        Priority: excerpt -> first section prose body.
        """
        import html
        import re
        from django.utils.html import strip_tags

        def _first_paragraph(raw):
            if not raw:
                return ""
            parts = [p.strip() for p in re.split(r"\r?\n\s*\r?\n", str(raw)) if p.strip()]
            return parts[0] if parts else ""

        raw_text = (self.excerpt or "").strip()
        if not raw_text and self.pk:
            for section in self.sections.order_by("order"):
                candidate = _first_paragraph(section.body)
                if candidate:
                    raw_text = candidate
                    break

        clean = re.sub(r"\s+", " ", html.unescape(strip_tags(raw_text))).strip()
        if not clean:
            return ""
        if len(clean) <= max_chars:
            return clean
        clipped = clean[:max_chars]
        if " " in clipped:
            clipped = clipped.rsplit(" ", 1)[0]
        clipped = clipped.rstrip(" ,;:-")
        return f"{clipped}…"


LANGUAGE_CHOICES = [
    ("python",     "Python"),
    ("javascript", "JavaScript"),
    ("html",       "HTML"),
    ("css",        "CSS"),
    ("bash",       "Bash / Shell"),
    ("json",       "JSON"),
    ("sql",        "SQL"),
    ("plaintext",  "Plain text"),
]


class BlogSection(models.Model):
    """
    One content block inside a BlogPost.
    Order them however you like with the `order` field.
    Each section has optional heading, prose body, and an optional code block.
    """
    post = models.ForeignKey(BlogPost, on_delete=models.CASCADE, related_name="sections")
    order = models.PositiveSmallIntegerField(
        default=0,
        help_text="Sections are displayed lowest → highest. 0 = first."
    )
    heading = models.CharField(
        max_length=300, blank=True,
        help_text="Optional section heading displayed above this section."
    )
    body = models.TextField(
        blank=True,
        help_text=(
            "Prose for this section. "
            "Leave a blank line between paragraphs — they will each render as separate paragraphs."
        )
    )
    image = models.ImageField(
        upload_to="blog/sections/",
        blank=True,
        null=True,
        help_text="Optional image for this section (displays below the body, styled like the cover image)."
    )
    code_block = models.TextField(
        blank=True,
        help_text=(
            "Paste your code here exactly as you want it to appear. "
            "Indentation and line breaks are preserved."
        )
    )
    language = models.CharField(
        max_length=20,
        choices=LANGUAGE_CHOICES,
        default="python",
        help_text="Syntax-highlighting language for the code block above."
    )

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return f"Section {self.order}: {self.heading or '(no heading)'}"


# ─────────────────────────────────────────────



# ─────────────────────────────────────────────
#  EVENT  (unchanged)
# ─────────────────────────────────────────────

# class Event(models.Model):
#     # ── Core ──────────────────────────────────────────────
#     title = models.CharField(max_length=300)
#     slug = models.SlugField(unique=True)
#     tagline = models.CharField(
#         max_length=300, blank=True,
#         help_text="Short headline in the hero, e.g. 'Build your first app this weekend!'"
#     )
#     image = models.ImageField(
#         upload_to="events/", blank=True, null=True,
#         help_text="Banner image shown on the event card and detail page hero"
#     )

#     # ── Dates & Location ──────────────────────────────────
#     start_date = models.DateTimeField()
#     end_date = models.DateTimeField()
#     location = models.CharField(max_length=300, blank=True)
#     venue_name = models.CharField(
#         max_length=300, blank=True,
#         help_text="e.g. Code Campus Nigeria, Floor 3"
#     )
#     city = models.CharField(max_length=200, blank=True)

#     # ── About ─────────────────────────────────────────────
#     description = models.TextField(
#         blank=True,
#         help_text="General description shown above the schedule"
#     )

#     # ── Schedule ──────────────────────────────────────────
#     day1_title    = models.CharField(max_length=200, blank=True, help_text="e.g. Installation Party & Setup")
#     day1_schedule = models.TextField(blank=True, help_text="One item per line, e.g.\n09:00 — Registration\n10:00 — Welcome Session")
#     day2_title    = models.CharField(max_length=200, blank=True, help_text="e.g. Python & Django Workshop")
#     day2_schedule = models.TextField(blank=True, help_text="One item per line")
#     day3_title    = models.CharField(max_length=200, blank=True, help_text="e.g. Project Showcase — leave blank if no Day 3")
#     day3_schedule = models.TextField(blank=True, help_text="One item per line — leave blank if no Day 3")

#     # ── What you'll learn & Who should apply ─────────────
#     what_you_learn   = models.TextField(blank=True, help_text="One bullet per line, e.g.\nPython fundamentals\nDjango models and views")
#     who_should_apply = models.TextField(blank=True, help_text="One bullet per line, e.g.\nComplete beginners\nPeople switching careers")

#     # ── FAQ ───────────────────────────────────────────────
#     faq = models.TextField(
#         blank=True,
#         help_text=(
#             "Q&A pairs separated by a blank line. Format:\n"
#             "Q: Do I need experience?\n"
#             "A: No, beginners are welcome!\n\n"
#             "Q: Should I bring a laptop?\n"
#             "A: Yes please."
#         )
#     )

#     # ── Applications ─────────────────────────────────────
#     application_deadline = models.DateField(blank=True, null=True, help_text="Date applications close")
#     application_open     = models.BooleanField(default=True, help_text="Show the Register Interest button on the event page")

#     # ── Meta ─────────────────────────────────────────────
#     published  = models.BooleanField(default=False)
#     created_at = models.DateTimeField(auto_now_add=True)
#     updated_at = models.DateTimeField(auto_now=True)

#     class Meta:
#         ordering = ["start_date"]

#     def __str__(self):
#         return self.title

#     @property
#     def is_upcoming(self):
#         if not getattr(self, "start_date", None):
#             return False
#         return self.start_date >= timezone.now()

#     def day1_schedule_lines(self):
#         return [l.strip() for l in self.day1_schedule.splitlines() if l.strip()]

#     def day2_schedule_lines(self):
#         return [l.strip() for l in self.day2_schedule.splitlines() if l.strip()]

#     def day3_schedule_lines(self):
#         return [l.strip() for l in self.day3_schedule.splitlines() if l.strip()]

#     def what_you_learn_lines(self):
#         return [l.strip() for l in self.what_you_learn.splitlines() if l.strip()]

#     def who_should_apply_lines(self):
#         return [l.strip() for l in self.who_should_apply.splitlines() if l.strip()]

#     def faq_pairs(self):
#         pairs = []
#         current_q = None
#         current_a = []
#         for line in self.faq.splitlines():
#             line = line.strip()
#             if line.startswith("Q:"):
#                 if current_q:
#                     pairs.append((current_q, " ".join(current_a).strip()))
#                 current_q = line[2:].strip()
#                 current_a = []
#             elif line.startswith("A:") and current_q:
#                 current_a.append(line[2:].strip())
#             elif line and current_q:
#                 current_a.append(line)
#         if current_q:
#             pairs.append((current_q, " ".join(current_a).strip()))
#         return pairs

from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User
from coach.models import Coach
from sponsors.models import Sponsor
from partners.models import Partner

EVENT_WORKSHOP_TYPE_CHOICES = [
    ("in_person", "In-Person"),
    ("remote", "Online / Remote"),
]


class Event(models.Model):
    # ── Core ──────────────────────────────────────────────
    title = models.CharField(max_length=300)
    slug = models.SlugField(unique=True)
    tagline = models.CharField(
        max_length=300, blank=True,
        help_text="Short headline in the hero, e.g. 'Build your first app this weekend!'"
    )
    image = models.ImageField(
        upload_to="events/", blank=True, null=True,
        help_text="Banner image shown on the event card and detail page hero"
    )

    # ── Dates & Location ──────────────────────────────────
    workshop_type = models.CharField(
        max_length=20,
        choices=EVENT_WORKSHOP_TYPE_CHOICES,
        default="in_person",
        help_text="Workshop format selected for this event (In-Person or Online / Remote).",
    )
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    location = models.CharField(max_length=300, blank=True)
    venue_name = models.CharField(
        max_length=300, blank=True,
        help_text="e.g. Code Campus Nigeria, Floor 3"
    )
    meeting_url = models.URLField(
        max_length=500,
        blank=True,
        default="",
        verbose_name="Online meeting URL",
        help_text="Enter meeting URL if you chose to host this online (e.g. Zoom, Google Meet, or Microsoft Teams link).",
    )
    city = models.CharField(max_length=200, blank=True)
    country = models.CharField(
        max_length=200, blank=True,
        help_text="Country where the event is held (used for map and footer counters)."
    )
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, blank=True, null=True,
        help_text="GPS latitude — used on the event map page."
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, blank=True, null=True,
        help_text="GPS longitude — used on the event map page."
    )
    expected_attendees = models.PositiveIntegerField(
        default=50,
        help_text="Target number of expected attendees planned for this event."
    )

    # ── About ─────────────────────────────────────────────
    description = models.TextField(
        blank=True,
        help_text="General description shown above the schedule"
    )

    # ── Schedule ──────────────────────────────────────────
    day1_title    = models.CharField(max_length=200, blank=True, help_text="e.g. Installation Party & Setup")
    day1_schedule = models.TextField(blank=True, help_text="One item per line...")
    day2_title    = models.CharField(max_length=200, blank=True, help_text="e.g. Python & Django Workshop")
    day2_schedule = models.TextField(blank=True, help_text="One item per line")
    day3_title    = models.CharField(max_length=200, blank=True, help_text="e.g. Project Showcase...")
    day3_schedule = models.TextField(blank=True, help_text="One item per line...")

    # ── What you'll learn & Who should apply ─────────────
    what_you_learn   = models.TextField(blank=True, help_text="List the skills participants will gain. Enter one item per line.")
    who_should_apply = models.TextField(blank=True, help_text="Describe the ideal candidate. Enter one item per line.")

    # ── FAQ ───────────────────────────────────────────────
    faq = models.TextField(blank=True, help_text="Q&A pairs separated by a blank line. Format:\nQ: Do I need experience?\nA: No, beginners are welcome!")

    # ── Applications ─────────────────────────────────────
    application_deadline = models.DateField(blank=True, null=True, help_text="The date when applications will close.")
    application_open     = models.BooleanField(default=True, help_text="If checked, the 'Register Interest' button will be visible on the event page.")

    # ── Meta ─────────────────────────────────────────────
    published  = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    # ── Customization ────────────────────────────────────
    custom_html = models.TextField(
        blank=True,
        help_text="Custom HTML block to include on the event page (supports inline CSS & Tailwind classes). Renders alongside normal event description without overriding it."
    )
    sponsors_title = models.CharField(max_length=255, blank=True, default='', help_text="Override the 'Sponsors' section title")
    schedule_title = models.CharField(max_length=255, blank=True, default='', help_text="Override the 'Schedule' section title")

    # ── Owner & Co-Organizers ─────────────────────────────
    owner = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owned_events",
        help_text="The approved event organizer responsible for this specific execution."
    )
    co_organizers = models.ManyToManyField(
        User,
        related_name="co_organized_events",
        blank=True,
        help_text="Co-organizers assigned to help manage this event."
    )

    # ── Coaches & Sponsors (M2M via through-models) ───────
    coaches = models.ManyToManyField(
        Coach,
        through="EventCoach",
        related_name="events",
        blank=True,
    )
    sponsors = models.ManyToManyField(
        Sponsor,
        through="EventSponsor",
        related_name="events",
        blank=True,
    )
    partners = models.ManyToManyField(
        Partner,
        through="EventPartner",
        related_name="events",
        blank=True,
    )

    class Meta:
        ordering = ["start_date"]

    def save(self, *args, **kwargs):
        from django.utils.text import slugify
        if not self.slug:
            base_slug = slugify(self.title) or "python-weekend"
            new_slug = base_slug
            cnt = 1
            while Event.objects.filter(slug=new_slug).exclude(pk=self.pk).exists():
                new_slug = f"{base_slug}-{cnt}"
                cnt += 1
            self.slug = new_slug
        elif not self.published and self.pk:
            # Keep slug synced with title for unpublished draft events
            expected_base = slugify(self.title)
            if expected_base and not self.slug.startswith(expected_base):
                base_slug = expected_base
                new_slug = base_slug
                cnt = 1
                while Event.objects.filter(slug=new_slug).exclude(pk=self.pk).exists():
                    new_slug = f"{base_slug}-{cnt}"
                    cnt += 1
                self.slug = new_slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title

    def get_preview_url(self):
        from django.urls import reverse
        return reverse("content:event_preview", args=[self.pk])

    def can_preview(self, user):
        """Only superadmins and the event owner (lead organizer) can preview drafts."""
        if not user or not getattr(user, "is_authenticated", False):
            return False
        return bool(user.is_superuser or (self.owner_id is not None and user.pk == self.owner_id))

    def readiness_checks(self):
        """
        Return a non-blocking publish-readiness checklist as a list of
        (label, ok, hint) tuples.
        """
        now = timezone.now()
        dates_ok = bool(
            self.start_date
            and self.end_date
            and self.start_date > now
            and self.end_date >= self.start_date
        )

        if self.is_online:
            venue_check = (
                "Online meeting URL filled",
                bool((self.meeting_url or "").strip()),
                "Add the Zoom, Google Meet, or Teams link in Dates & Location (kept private from public visitors).",
            )
        else:
            venue_check = (
                "Venue name and address filled",
                bool((self.venue_name or "").strip() and (self.location or "").strip()),
                "Fill in both Venue name and Location in Dates & Location.",
            )

        has_coach = bool(self.pk and self.event_coaches.exists())
        has_open_form = bool(self.pk and self.application_forms.filter(is_open=True).exists())

        return [
            (
                "Banner image uploaded",
                bool(self.image),
                "Upload a banner image in Core → Image.",
            ),
            (
                "Tagline and About filled in",
                bool((self.tagline or "").strip() and (self.description or "").strip()),
                "Add a short Tagline in Core and an event Description in About.",
            ),
            (
                "Start & end dates set in the future",
                dates_ok,
                "Set upcoming Start date and End date in Dates & Location.",
            ),
            venue_check,
            (
                "Schedule Day 1 filled",
                bool(self.day1_schedule_lines()),
                "Add Day 1 schedule items in the Schedule section.",
            ),
            (
                "At least one coach attached",
                has_coach,
                "Attach at least one coach in the Coaches inline at the bottom of the Event form.",
            ),
            (
                "Application form open & enabled",
                bool(self.application_open and has_open_form),
                "Create an open Form under Applications → Forms and tick Application open on this Event.",
            ),
        ]

    @property
    def is_online(self):
        return self.workshop_type == "remote"

    @property
    def is_upcoming(self):
        if not getattr(self, "start_date", None):
            return False
        return self.start_date >= timezone.now()

    def event_dates(self):
        """
        Return the list of calendar dates (in the active timezone) covered by this event
        when it spans 1 to 7 days. For longer spans, returns an empty list so templates
        can fall back to a start — end date range.
        """
        if not self.start_date:
            return []
        start_dt = timezone.localtime(self.start_date) if timezone.is_aware(self.start_date) else self.start_date
        start_d = start_dt.date()
        if not self.end_date:
            return [start_d]
        end_dt = timezone.localtime(self.end_date) if timezone.is_aware(self.end_date) else self.end_date
        end_d = end_dt.date()
        if end_d <= start_d:
            return [start_d]
        num_days = (end_d - start_d).days + 1
        if num_days > 7:
            return []
        return [start_d + timezone.timedelta(days=i) for i in range(num_days)]

    def event_time_summary(self):
        """
        Return a descriptive per-day time string using the start and end times
        configured in Admin (e.g. 'Friday 12:00 PM – 6:00 PM • Saturday 12:00 PM – 6:00 PM WAT').
        """
        if not self.start_date:
            return ""
        from django.utils.formats import date_format

        start_dt = timezone.localtime(self.start_date) if timezone.is_aware(self.start_date) else self.start_date
        start_time_str = date_format(start_dt, "g:i A")

        if self.end_date:
            end_dt = timezone.localtime(self.end_date) if timezone.is_aware(self.end_date) else self.end_date
            end_time_str = date_format(end_dt, "g:i A")
            tz_str = date_format(end_dt, "T").strip()
            time_range = f"{start_time_str} – {end_time_str}"
        else:
            tz_str = date_format(start_dt, "T").strip()
            time_range = start_time_str

        tz_suffix = f" {tz_str}" if tz_str else ""
        dates = self.event_dates()
        if dates:
            parts = [f"{date_format(day, 'l')} {time_range}" for day in dates]
            return " • ".join(parts) + tz_suffix
        return f"{time_range}{tz_suffix}"

    def event_time_rows(self):
        """
        Return a list of per-day dicts ({day, date, time}) for vertical display
        in the dedicated Event Time section.
        """
        if not self.start_date:
            return []
        from django.utils.formats import date_format

        start_dt = timezone.localtime(self.start_date) if timezone.is_aware(self.start_date) else self.start_date
        start_time_str = date_format(start_dt, "g:i A")

        if self.end_date:
            end_dt = timezone.localtime(self.end_date) if timezone.is_aware(self.end_date) else self.end_date
            end_time_str = date_format(end_dt, "g:i A")
            tz_str = date_format(end_dt, "T").strip()
            time_range = f"{start_time_str} – {end_time_str}" + (f" {tz_str}" if tz_str else "")
        else:
            tz_str = date_format(start_dt, "T").strip()
            time_range = start_time_str + (f" {tz_str}" if tz_str else "")

        dates = self.event_dates()
        if dates:
            return [
                {
                    "day": date_format(day, "l"),
                    "date": date_format(day, "F j, Y"),
                    "time": time_range,
                }
                for day in dates
            ]

        date_span = date_format(start_dt, "l, F j, Y")
        if self.end_date:
            date_span = f"{date_span} — {date_format(end_dt, 'l, F j, Y')}"
        return [{"day": date_span, "date": "", "time": time_range}]

    @property
    def is_application_open(self):
        if not getattr(self, "application_open", False):
            return False
        if not self.is_upcoming:
            return False
        if self.application_deadline and self.application_deadline < timezone.now().date():
            return False
        return True

    def clean(self):
        from django.core.exceptions import ValidationError
        today = timezone.now().date()
        errors = {}

        if self.application_deadline:
            old_deadline = None
            if self.pk:
                old_deadline = (
                    Event.objects.filter(pk=self.pk)
                    .values_list("application_deadline", flat=True)
                    .first()
                )
            deadline_changed = (not self.pk) or (self.application_deadline != old_deadline)
            if (
                deadline_changed
                and self.is_upcoming
                and self.application_open
                and self.application_deadline < today
            ):
                errors["application_deadline"] = "The application deadline cannot be in the past."
            if self.start_date and self.application_deadline > self.start_date.date():
                errors["application_deadline"] = "The application deadline cannot be after the event start date."

        if self.start_date and self.end_date and self.end_date < self.start_date:
            errors["end_date"] = "The event end date cannot be before the start date."

        if self.workshop_type != "remote" and (self.meeting_url or "").strip():
            errors["meeting_url"] = "Meeting URL can only be entered when the workshop is hosted Online / Remote."

        if self.workshop_type == "remote":
            if (self.location or "").strip():
                errors["location"] = "Physical location cannot be entered for an Online / Remote workshop."
            if (self.venue_name or "").strip():
                errors["venue_name"] = "Venue name cannot be entered for an Online / Remote workshop."
            if self.latitude is not None:
                errors["latitude"] = "Latitude cannot be entered for an Online / Remote workshop."
            if self.longitude is not None:
                errors["longitude"] = "Longitude cannot be entered for an Online / Remote workshop."

        if errors:
            raise ValidationError(errors)

    def day1_schedule_lines(self):
        return [l.strip() for l in self.day1_schedule.splitlines() if l.strip()]

    def day2_schedule_lines(self):
        return [l.strip() for l in self.day2_schedule.splitlines() if l.strip()]

    def day3_schedule_lines(self):
        return [l.strip() for l in self.day3_schedule.splitlines() if l.strip()]

    def what_you_learn_lines(self):
        return [l.strip() for l in self.what_you_learn.splitlines() if l.strip()]

    def who_should_apply_lines(self):
        return [l.strip() for l in self.who_should_apply.splitlines() if l.strip()]

    def faq_pairs(self):
        pairs = []
        current_q = None
        current_a = []
        for line in self.faq.splitlines():
            line = line.strip()
            if line.startswith("Q:"):
                if current_q:
                    pairs.append((current_q, " ".join(current_a).strip()))
                current_q = line[2:].strip()
                current_a = []
            elif line.startswith("A:") and current_q:
                current_a.append(line[2:].strip())
            elif line and current_q:
                current_a.append(line)
        if current_q:
            pairs.append((current_q, " ".join(current_a).strip()))
        return pairs


# ─────────────────────────────────────────────
#  PAGE CONTENT  (editable text fields per page)
# ─────────────────────────────────────────────

class PageContent(models.Model):
    """
    One editable text block on a specific page.

    Rows are pre-created by a data migration — admins simply click a row
    and edit the `value` field.  The `label` and `admin_help_text` fields
    tell the admin exactly what to write.

    In templates use:
        {% load content_tags %}
        {% get_content "home_hero_headline" as text %}
        {{ text|default:"Fallback text" }}
    """

    CONTENT_TYPE_CHOICES = [
        ("text",     "Plain text (single line)"),
        ("richtext", "Rich text (multi-paragraph)"),
        ("image",    "Image upload"),
    ]

    PAGE_CHOICES = [
        ("home",        "Home"),
        ("about",       "About"),
        ("support",     "Support Us"),
        ("sponsors",    "Sponsors"),
        ("partners",    "Partners"),
        ("contribute",  "Contribute"),
        ("resources",   "Resources"),
        ("newsletter",  "Newsletter"),
        ("faq",         "FAQ"),
        ("coc",         "Code of Conduct"),
        ("jobs",        "Jobs"),
        ("global",      "Global (all pages)"),
    ]

    page = models.CharField(
        max_length=50,
        choices=PAGE_CHOICES,
        default="home",
        db_index=True,
        help_text="Which page this content block belongs to.",
    )
    key = models.CharField(
        max_length=100,
        unique=True,
        help_text=(
            "Unique machine identifier used in templates, e.g. 'home_hero_headline'. "
            "Do not change this after creation."
        ),
    )
    label = models.CharField(
        max_length=255,
        help_text="Human-readable name shown as the field label in the admin list, e.g. 'Hero — Main Headline'.",
    )
    admin_help_text = models.CharField(
        max_length=500,
        blank=True,
        help_text=(
            "Hint shown to the admin when editing this field, "
            "e.g. 'The big bold headline over the hero image. Keep it inspiring, under 12 words.'"
        ),
    )
    value = models.TextField(
        blank=True,
        help_text="The content that will appear on the page. Leave blank to use the template default.",
    )
    image = models.ImageField(
        upload_to="site_content/",
        blank=True,
        null=True,
        help_text="Used for image content blocks (e.g. Home Page hero background). Clear to revert to the default image.",
    )
    content_type = models.CharField(
        max_length=20,
        choices=CONTENT_TYPE_CHOICES,
        default="text",
        help_text="'Plain text' for short labels/headings; 'Rich text' for paragraphs; 'Image upload' for banners.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["page", "key"]
        verbose_name = "Website Content"
        verbose_name_plural = "Website Content"

    def __str__(self):
        return f"[{self.get_page_display()}] {self.label}"


# ─────────────────────────────────────────────
#  WEBSITE MENU ITEMS
# ─────────────────────────────────────────────

class WebsiteMenuItem(models.Model):
    """
    A single navigation link for the header or footer.

    Header structure
    ────────────────
    • Top-level items with no `parent` render as plain links or dropdown triggers.
    • Items with a `parent` render as dropdown children.

    Footer structure
    ────────────────
    • All footer items are grouped by their `footer_column` value,
      which becomes the column heading (e.g. "Python Weekend", "Support Us").

    URL guidance
    ────────────
    Store absolute paths such as /about/ or /events/.
    Named URL patterns ({% url … %}) cannot be used here — store the resolved path instead.
    """

    POSITION_CHOICES = [
        ("header", "Header"),
        ("footer", "Footer"),
    ]

    label = models.CharField(
        max_length=100,
        help_text="Display text shown in the navigation, e.g. 'Support Us'.",
    )
    url = models.CharField(
        max_length=255,
        help_text="Absolute path, e.g. /about/ or /events/. Use / for homepage.",
    )
    position = models.CharField(
        max_length=20,
        choices=POSITION_CHOICES,
        default="header",
        db_index=True,
        help_text="Where this item appears.",
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="children",
        help_text=(
            "Leave blank for top-level items. "
            "Set to a top-level header item to make this a dropdown child."
        ),
    )
    footer_column = models.CharField(
        max_length=100,
        blank=True,
        help_text=(
            "Footer only — the column heading this link belongs to, "
            "e.g. 'Python Weekend' or 'Support Us'. Leave blank for header items."
        ),
    )
    order = models.PositiveSmallIntegerField(
        default=0,
        help_text="Lower numbers appear first. Items with the same order are sorted alphabetically.",
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Uncheck to hide this item without deleting it.",
    )
    open_in_new_tab = models.BooleanField(
        default=False,
        help_text="Check to open this link in a new browser tab (e.g. for external links).",
    )

    class Meta:
        ordering = ["position", "order", "label"]
        verbose_name = "Website Menu"
        verbose_name_plural = "Website Menus"

    def __str__(self):
        parent_str = f" › {self.parent.label}" if self.parent_id else ""
        return f"[{self.get_position_display()}]{parent_str} {self.label}"


# ─────────────────────────────────────────────
#  FOOTER CONFIG  (singleton)
# ─────────────────────────────────────────────

class FooterConfig(models.Model):
    """
    Global footer settings — there should only ever be one row.
    Managed via the admin as a singleton (only 'Change' is exposed, never 'Add').

    If no row exists, templates fall back to hard-coded defaults.
    """
    tagline = models.CharField(
        max_length=255,
        default="Start with Python. Build with AI.",
        help_text="Short tagline shown under the Python Weekend logo in the footer.",
    )
    copyright_text = models.CharField(
        max_length=500,
        default="© {year} Python Weekend · An initiative of Code Campus International.",
        help_text=(
            "Copyright line shown at the bottom of every page. "
            "Use {year} as a placeholder and it will be replaced with the current year. "
            "The static fallback in the template renders \"Code Campus International\" as a clickable link automatically."
        ),
    )
    facebook_url  = models.URLField(blank=True, default="https://facebook.com",  help_text="Facebook page URL.")
    instagram_url = models.URLField(blank=True, default="https://instagram.com", help_text="Instagram profile URL.")
    twitter_url   = models.URLField(blank=True, default="https://x.com",         help_text="X / Twitter profile URL.")
    linkedin_url  = models.URLField(blank=True, default="https://linkedin.com",  help_text="LinkedIn page URL.")

    class Meta:
        verbose_name = "Footer Configuration"
        verbose_name_plural = "Footer Configuration"

    def __str__(self):
        return "Footer Configuration"

    def get_copyright(self):
        from django.utils import timezone
        return self.copyright_text.replace("{year}", str(timezone.now().year))


# ─────────────────────────────────────────────
#  LEGACY STUBS  (kept so existing migrations don't break; not used in templates)
# ─────────────────────────────────────────────

class WebsiteContent(models.Model):
    """Legacy stub — superseded by PageContent. Kept to avoid migration conflicts."""
    title = models.CharField(max_length=255)
    body = models.TextField(blank=True)
    location_identifier = models.CharField(max_length=100, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        managed = True
        verbose_name = "Website Content (Legacy)"
        verbose_name_plural = "Website Content (Legacy)"

    def __str__(self):
        return self.title


class WebsiteMenus(models.Model):
    """Legacy stub — superseded by WebsiteMenuItem. Kept to avoid migration conflicts."""
    POSITION_CHOICES = [
        ("header", "Header"),
        ("footer", "Footer"),
        ("sidebar", "Sidebar"),
    ]
    name = models.CharField(max_length=100)
    url = models.CharField(max_length=255)
    position = models.CharField(max_length=50, choices=POSITION_CHOICES, default="header")
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        managed = True
        verbose_name = "Website Menu (Legacy)"
        verbose_name_plural = "Website Menus (Legacy)"

    def __str__(self):
        return f"{self.name} ({self.get_position_display()})"


# ─────────────────────────────────────────────
#  EVENT ↔ COACH  (through-model)
# ─────────────────────────────────────────────

class EventCoach(models.Model):
    """Links a Coach to an Event, with an optional per-event role and display order."""
    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, related_name="event_coaches"
    )
    coach = models.ForeignKey(
        Coach, on_delete=models.CASCADE, related_name="event_assignments"
    )
    role = models.CharField(
        max_length=200, blank=True,
        help_text="Override the coach's default role for this event, e.g. 'Lead Mentor'."
    )
    order = models.PositiveSmallIntegerField(
        default=0,
        help_text="Lower numbers appear first in the coach list."
    )

    class Meta:
        ordering = ["order"]
        unique_together = [("event", "coach")]
        verbose_name = "Event Coach"
        verbose_name_plural = "Event Coaches"

    def __str__(self):
        return f"{self.coach.name} @ {self.event.title}"


# ─────────────────────────────────────────────
#  EVENT ↔ SPONSOR  (through-model)
# ─────────────────────────────────────────────

class EventSponsor(models.Model):
    """Links a Sponsor to an Event, with an optional description override and display order."""
    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, related_name="event_sponsors"
    )
    sponsor = models.ForeignKey(
        Sponsor, on_delete=models.CASCADE, related_name="event_appearances"
    )
    description = models.CharField(
        max_length=300, blank=True,
        help_text="Short blurb about this sponsor's contribution to this specific event."
    )
    order = models.PositiveSmallIntegerField(
        default=0,
        help_text="Lower numbers appear first in the sponsor list."
    )

    class Meta:
        ordering = ["order"]
        unique_together = [("event", "sponsor")]
        verbose_name = "Event Sponsor"
        verbose_name_plural = "Event Sponsors"

    def __str__(self):
        return f"{self.sponsor.name} @ {self.event.title}"

    @property
    def name(self):
        return self.sponsor.name if self.sponsor else ""

    @property
    def logo(self):
        return self.sponsor.logo if self.sponsor else None

    @property
    def website(self):
        return self.sponsor.website if self.sponsor else ""


class EventPartner(models.Model):
    """Links a Partner to an Event, with an optional description override and display order."""
    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, related_name="event_partners"
    )
    partner = models.ForeignKey(
        Partner, on_delete=models.CASCADE, related_name="event_appearances"
    )
    description = models.CharField(
        max_length=300, blank=True,
        help_text="Short blurb about this partner's contribution to this specific event."
    )
    order = models.PositiveSmallIntegerField(
        default=0,
        help_text="Lower numbers appear first in the partner list."
    )

    class Meta:
        ordering = ["order"]
        unique_together = [("event", "partner")]
        verbose_name = "Event Partner"
        verbose_name_plural = "Event Partners"

    def __str__(self):
        return f"{self.partner.name} @ {self.event.title}"

    @property
    def name(self):
        return self.partner.name if self.partner else ""

    @property
    def logo(self):
        return self.partner.logo if self.partner else None

    @property
    def website(self):
        return self.partner.website if self.partner else ""


# ─────────────────────────────────────────────
#  EVENT PHOTOS  (organizer-uploaded gallery)
# ─────────────────────────────────────────────

EVENT_PHOTO_MAX_BYTES = 8 * 1024 * 1024  # 8 MB
EVENT_PHOTO_ALLOWED_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")


def validate_event_photo(file_obj):
    """Validate newly uploaded event gallery images (type & size)."""
    import os
    from django.core.exceptions import ValidationError
    from django.core.files.uploadedfile import UploadedFile

    if not file_obj:
        return

    name = getattr(file_obj, "name", "") or ""
    ext = os.path.splitext(name)[1].lower()
    if ext and ext not in EVENT_PHOTO_ALLOWED_EXTENSIONS:
        raise ValidationError(
            "Unsupported image format. Please upload JPG, PNG, or WebP images."
        )

    # Check size on newly uploaded files only (avoid remote storage fetches on re-save)
    raw_file = getattr(file_obj, "file", file_obj)
    if isinstance(raw_file, UploadedFile) or isinstance(file_obj, UploadedFile):
        size = getattr(file_obj, "size", 0) or 0
        if size > EVENT_PHOTO_MAX_BYTES:
            raise ValidationError(
                "Each photo must be 8 MB or smaller."
            )


class EventPhoto(models.Model):
    """Gallery photo uploaded by an organizer or admin for an Event."""
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name="photos",
    )
    image = models.ImageField(
        upload_to="events/gallery/",
        validators=[validate_event_photo],
        help_text="Upload a JPG, PNG, or WebP photo (max 8 MB).",
    )
    order = models.PositiveSmallIntegerField(
        default=0,
        help_text="Lower numbers appear first in the event gallery.",
    )
    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_event_photos",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "Event Photo"
        verbose_name_plural = "Event Photos"

    def __str__(self):
        return f"Photo #{self.pk or 'new'} — {self.event.title}"
