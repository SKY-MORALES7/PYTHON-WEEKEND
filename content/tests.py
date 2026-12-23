import io
import json
import shutil
import tempfile

from PIL import Image
from django.contrib.auth.models import Group, Permission, User
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import Event, EventPhoto, validate_event_photo


def _make_test_image(name="photo.png", fmt="PNG", color=(22, 33, 62)):
    buf = io.BytesIO()
    img = Image.new("RGB", (120, 90), color=color)
    img.save(buf, format=fmt)
    return SimpleUploadedFile(name, buf.getvalue(), content_type=f"image/{fmt.lower()}")


class EventGalleryTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._tmp_media = tempfile.mkdtemp(prefix="pw_test_media_")

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(cls._tmp_media, ignore_errors=True)

    def setUp(self):
        self._override = override_settings(
            MEDIA_ROOT=self._tmp_media,
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            },
            ALLOWED_HOSTS=["*"],
        )
        self._override.enable()
        self.addCleanup(self._override.disable)

        self.past_event = Event.objects.create(
            title="Python Weekend - Abuja 2025",
            slug="pw-abuja-2025",
            description="An awesome past workshop.",
            city="Abuja",
            country="Nigeria",
            start_date=timezone.now() - timezone.timedelta(days=30),
            end_date=timezone.now() - timezone.timedelta(days=28),
            application_deadline=(timezone.now() - timezone.timedelta(days=40)).date(),
            application_open=False,
            published=True,
        )

    def _add_photos(self, count):
        created = []
        for idx in range(count):
            created.append(
                EventPhoto.objects.create(
                    event=self.past_event,
                    image=_make_test_image(f"event_{idx}.png"),
                    order=idx + 1,
                )
            )
        return created

    def test_gallery_hidden_when_event_has_no_photos(self):
        resp = self.client.get(f"/content/events/{self.past_event.slug}/")
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'id="gallery"')
        self.assertNotContains(resp, 'id="pw-gallery-modal"')

    def test_gallery_upright_static_grid_for_1_to_4_photos(self):
        # 1 photo: upright grid, modal present, Prev/Next arrows hidden
        self._add_photos(1)
        resp1 = self.client.get(f"/content/events/{self.past_event.slug}/")
        self.assertEqual(resp1.status_code, 200)
        self.assertContains(resp1, 'class="pw-gallery-card pw-gallery-card--static"')
        self.assertNotContains(resp1, 'class="pw-gallery-card pw-gallery-card--tilted"')
        self.assertNotContains(resp1, 'id="pw-gallery-marquee"')
        self.assertContains(resp1, 'id="pw-gallery-modal"')
        self.assertNotContains(resp1, 'id="pw-lightbox-next"')

        # 4 photos total: still upright static grid (not tilted, not marquee), arrows present
        self._add_photos(3)
        resp4 = self.client.get(f"/content/events/{self.past_event.slug}/")
        self.assertEqual(resp4.status_code, 200)
        self.assertContains(resp4, 'class="pw-gallery-card pw-gallery-card--static"')
        self.assertNotContains(resp4, 'class="pw-gallery-card pw-gallery-card--tilted"')
        self.assertNotContains(resp4, 'id="pw-gallery-marquee"')
        self.assertContains(resp4, 'id="pw-lightbox-prev"')
        self.assertContains(resp4, 'id="pw-lightbox-next"')

    def test_gallery_tilted_marquee_for_5_or_more_photos(self):
        self._add_photos(5)
        resp = self.client.get(f"/content/events/{self.past_event.slug}/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id="pw-gallery-marquee"')
        self.assertContains(resp, 'class="pw-gallery-card pw-gallery-card--tilted"')
        self.assertContains(resp, "pw-marquee-duplicate")
        self.assertNotContains(resp, 'class="pw-gallery-card pw-gallery-card--static"')

        # Gallery appears right below About section
        html = resp.content.decode("utf-8")
        self.assertLess(html.index('id="about"'), html.index('id="gallery"'))

        # Deduplicated JSON array has exactly 5 items for lightbox navigation
        marker = '<script id="pw-event-photos-data" type="application/json">'
        start = html.index(marker) + len(marker)
        end = html.index("</script>", start)
        photos_json = json.loads(html[start:end])
        self.assertEqual(len(photos_json), 5)

    def test_organizer_bulk_upload_on_past_event_in_admin(self):
        organizer = User.objects.create_user(
            "org_lead", "org@example.com", "StrongPass123!", is_staff=True
        )
        other_org = User.objects.create_user(
            "other_org", "other@example.com", "StrongPass123!", is_staff=True
        )
        org_group, _ = Group.objects.get_or_create(name="Organizers")
        for model_cls in (Event, EventPhoto):
            ct = ContentType.objects.get_for_model(model_cls)
            org_group.permissions.add(*Permission.objects.filter(content_type=ct))
        organizer.groups.add(org_group)
        other_org.groups.add(org_group)

        self.past_event.owner = organizer
        self.past_event.save()

        # Other organizer cannot open this event's change page
        self.client.login(username="other_org", password="StrongPass123!")
        blocked = self.client.get(f"/admin/content/event/{self.past_event.pk}/change/")
        self.assertEqual(blocked.status_code, 302)

        # Event owner logs in and bulk-uploads 3 photos onto a PAST event (past deadline)
        self.client.login(username="org_lead", password="StrongPass123!")
        url = f"/admin/content/event/{self.past_event.pk}/change/"
        get_resp = self.client.get(url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, "bulk_photos")

        post_data = {
            "title": self.past_event.title,
            "slug": self.past_event.slug,
            "tagline": "",
            "published": "on",
            "start_date_0": self.past_event.start_date.strftime("%Y-%m-%d"),
            "start_date_1": self.past_event.start_date.strftime("%H:%M:%S"),
            "end_date_0": self.past_event.end_date.strftime("%Y-%m-%d"),
            "end_date_1": self.past_event.end_date.strftime("%H:%M:%S"),
            "location": "",
            "venue_name": "",
            "city": "Abuja",
            "country": "Nigeria",
            "description": self.past_event.description,
            "day1_title": "",
            "day1_schedule": "",
            "day2_title": "",
            "day2_schedule": "",
            "day3_title": "",
            "day3_schedule": "",
            "what_you_learn": "",
            "who_should_apply": "",
            "faq": "",
            "application_deadline": self.past_event.application_deadline.strftime("%Y-%m-%d"),
            "expected_attendees": "50",
            "custom_html": "",
            "sponsors_title": "",
            "schedule_title": "",
            # Inline management forms (all empty)
            "photos-TOTAL_FORMS": "0",
            "photos-INITIAL_FORMS": "0",
            "photos-MIN_NUM_FORMS": "0",
            "photos-MAX_NUM_FORMS": "1000",
            "event_coaches-TOTAL_FORMS": "0",
            "event_coaches-INITIAL_FORMS": "0",
            "event_coaches-MIN_NUM_FORMS": "0",
            "event_coaches-MAX_NUM_FORMS": "1000",
            "event_sponsors-TOTAL_FORMS": "0",
            "event_sponsors-INITIAL_FORMS": "0",
            "event_sponsors-MIN_NUM_FORMS": "0",
            "event_sponsors-MAX_NUM_FORMS": "1000",
            "bulk_photos": [
                _make_test_image("bulk_1.png"),
                _make_test_image("bulk_2.png"),
                _make_test_image("bulk_3.png"),
            ],
        }
        post_resp = self.client.post(url, post_data)
        self.assertEqual(post_resp.status_code, 302)
        photos = list(self.past_event.photos.all())
        self.assertEqual(len(photos), 3)
        self.assertTrue(all(p.uploaded_by == organizer for p in photos))
        self.assertEqual([p.order for p in photos], [1, 2, 3])

        # Adding 2 more photos via inline rows with default order=0 auto-appends as 4, 5
        inline_post = {
            **post_data,
            "bulk_photos": [],
            "photos-TOTAL_FORMS": "5",
            "photos-INITIAL_FORMS": "3",
            "photos-0-id": str(photos[0].pk),
            "photos-0-event": str(self.past_event.pk),
            "photos-0-order": "1",
            "photos-1-id": str(photos[1].pk),
            "photos-1-event": str(self.past_event.pk),
            "photos-1-order": "2",
            "photos-2-id": str(photos[2].pk),
            "photos-2-event": str(self.past_event.pk),
            "photos-2-order": "3",
            "photos-3-id": "",
            "photos-3-event": str(self.past_event.pk),
            "photos-3-image": _make_test_image("inline_4.png"),
            "photos-3-order": "0",
            "photos-4-id": "",
            "photos-4-event": str(self.past_event.pk),
            "photos-4-image": _make_test_image("inline_5.png"),
            "photos-4-order": "0",
        }
        inline_resp = self.client.post(url, inline_post)
        self.assertEqual(inline_resp.status_code, 302)
        all_photos = list(self.past_event.photos.all())
        self.assertEqual([p.order for p in all_photos], [1, 2, 3, 4, 5])

    def test_invalid_photo_format_rejected(self):
        bad_file = SimpleUploadedFile("notes.txt", b"hello", content_type="text/plain")
        with self.assertRaises(ValidationError):
            validate_event_photo(bad_file)

    def test_past_event_allows_past_deadline_on_edit(self):
        # Even if application_deadline is changed/filled in on a past event, clean() must allow it
        self.past_event.application_deadline = (timezone.now() - timezone.timedelta(days=35)).date()
        self.past_event.full_clean()

    def test_past_event_with_stale_application_open_auto_closes_on_admin_save(self):
        self.past_event.application_open = True
        self.past_event.save()
        User.objects.create_superuser("superphoto", "super@example.com", "StrongPass123!")
        self.client.login(username="superphoto", password="StrongPass123!")

        url = f"/admin/content/event/{self.past_event.pk}/change/"
        get_resp = self.client.get(url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, "Applications are automatically closed because this event")

        post_resp = self.client.post(url, {
            "title": self.past_event.title,
            "slug": self.past_event.slug,
            "tagline": "",
            "published": "on",
            "application_open": "on",
            "start_date_0": self.past_event.start_date.strftime("%Y-%m-%d"),
            "start_date_1": self.past_event.start_date.strftime("%H:%M:%S"),
            "end_date_0": self.past_event.end_date.strftime("%Y-%m-%d"),
            "end_date_1": self.past_event.end_date.strftime("%H:%M:%S"),
            "location": "",
            "venue_name": "",
            "city": "Abuja",
            "country": "Nigeria",
            "description": self.past_event.description,
            "day1_title": "",
            "day1_schedule": "",
            "day2_title": "",
            "day2_schedule": "",
            "day3_title": "",
            "day3_schedule": "",
            "what_you_learn": "",
            "who_should_apply": "",
            "faq": "",
            "application_deadline": self.past_event.application_deadline.strftime("%Y-%m-%d"),
            "expected_attendees": "50",
            "custom_html": "",
            "sponsors_title": "",
            "schedule_title": "",
            "photos-TOTAL_FORMS": "0",
            "photos-INITIAL_FORMS": "0",
            "photos-MIN_NUM_FORMS": "0",
            "photos-MAX_NUM_FORMS": "1000",
            "event_coaches-TOTAL_FORMS": "0",
            "event_coaches-INITIAL_FORMS": "0",
            "event_coaches-MIN_NUM_FORMS": "0",
            "event_coaches-MAX_NUM_FORMS": "1000",
            "event_sponsors-TOTAL_FORMS": "0",
            "event_sponsors-INITIAL_FORMS": "0",
            "event_sponsors-MIN_NUM_FORMS": "0",
            "event_sponsors-MAX_NUM_FORMS": "1000",
            "bulk_photos": [_make_test_image("recap.png")],
        })
        self.assertEqual(post_resp.status_code, 302)
        self.past_event.refresh_from_db()
        self.assertFalse(self.past_event.application_open)
        self.assertEqual(self.past_event.photos.count(), 1)

    def test_blog_posts_admin_is_superuser_only(self):
        org = User.objects.create_user("org_noblog", "noblog@example.com", "StrongPass123!", is_staff=True)
        super_user = User.objects.create_superuser("superblog", "superblog@example.com", "StrongPass123!")

        self.client.login(username="org_noblog", password="StrongPass123!")
        self.assertEqual(self.client.get("/admin/content/blogpost/").status_code, 403)
        admin_index = self.client.get("/admin/")
        self.assertNotContains(admin_index, "/admin/content/blogpost/")

        self.client.login(username="superblog", password="StrongPass123!")
        self.assertEqual(self.client.get("/admin/content/blogpost/").status_code, 200)


class _SyncThread:
    """Runs background email worker synchronously inside unit tests."""
    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target = target
        self._args = args
        self._kwargs = kwargs or {}

    def start(self):
        if self._target:
            self._target(*self._args, **self._kwargs)


@override_settings(
    ALLOWED_HOSTS=["*"],
    EMAIL_ENABLED=True,
    DEFAULT_FROM_EMAIL="Python Weekend <hello@pythonweekend.org>",
    SITE_URL="https://pythonweekend.org",
)
class BlogPostEmailNotificationTests(TestCase):
    def setUp(self):
        from subscribers.models import Subscriber

        self.superadmin = User.objects.create_superuser(
            "blog_super", "super@pythonweekend.org", "StrongPass123!"
        )
        self.sub_alice = Subscriber.objects.create(email="alice@example.com", is_active=True)
        self.sub_bob = Subscriber.objects.create(email="bob@example.com", is_active=True)
        self.sub_inactive = Subscriber.objects.create(email="unsub@example.com", is_active=False)

    def test_get_email_preview_priority_and_truncation(self):
        from .models import BlogPost, BlogSection

        post = BlogPost.objects.create(
            title="Intro to Python",
            slug="intro-to-python",
            excerpt="",
            published=False,
        )
        BlogSection.objects.create(
            post=post,
            order=0,
            heading="Getting Started",
            body="First paragraph from section body explaining Python basics.\n\nSecond paragraph should not be included.",
        )
        self.assertEqual(
            post.get_email_preview(),
            "First paragraph from section body explaining Python basics.",
        )

        # Explicit excerpt takes highest priority and truncates cleanly at word boundary
        long_excerpt = " ".join(["Python"] * 80)
        post.excerpt = f"<p>{long_excerpt}</p>"
        post.save()
        preview = post.get_email_preview(max_chars=60)
        self.assertTrue(preview.endswith("…"))
        self.assertLessEqual(len(preview), 61)
        self.assertNotIn("<p>", preview)

    def test_format_blog_post_email_text_only_and_underlined_read_more(self):
        from core.utils import format_blog_post_email

        subject, text_msg, html_msg = format_blog_post_email(
            title="Building Your First Django App",
            preview_text="Learn how to build and deploy a Django project in one weekend.",
            post_url="https://pythonweekend.org/content/blog/first-django-app/",
            unsubscribe_url="https://pythonweekend.org/newsletter/unsubscribe/tok123/",
            author="Python Weekend Team",
            published_date_str="December 16, 2026",
        )
        self.assertIn("New Blog Post: Building Your First Django App", subject)
        self.assertIn("https://pythonweekend.org/content/blog/first-django-app/", text_msg)
        self.assertIn("https://pythonweekend.org/newsletter/unsubscribe/tok123/", text_msg)
        # Text-only: no embedded images
        self.assertNotIn("<img", html_msg)
        # Underlined blue Read more link with hover/active style
        self.assertIn('class="pw-read-more"', html_msg)
        self.assertIn("text-decoration: underline", html_msg)
        self.assertIn("a.pw-read-more:hover", html_msg)
        self.assertIn("Read more &rarr;", html_msg)
        self.assertIn('href="https://pythonweekend.org/content/blog/first-django-app/"', html_msg)
        self.assertIn('href="https://pythonweekend.org/newsletter/unsubscribe/tok123/"', html_msg)

    def test_admin_draft_vs_publish_and_no_duplicate_on_reedit(self):
        from unittest.mock import patch
        from .models import BlogPost

        self.client.login(username="blog_super", password="StrongPass123!")
        sent_calls = []

        def fake_send(**kwargs):
            sent_calls.append(kwargs)

        now = timezone.now()
        base_payload = {
            "title": "Abuja Workshop Recap",
            "slug": "abuja-workshop-recap",
            "author": "Ada Lovelace",
            "published_at_0": now.strftime("%Y-%m-%d"),
            "published_at_1": now.strftime("%H:%M:%S"),
            "notify_subscribers": "on",
            "excerpt": "",
            "sections-TOTAL_FORMS": "1",
            "sections-INITIAL_FORMS": "0",
            "sections-MIN_NUM_FORMS": "0",
            "sections-MAX_NUM_FORMS": "1000",
            "sections-0-order": "0",
            "sections-0-heading": "Highlights",
            "sections-0-body": "Over fifty beginners wrote their first Python web app in Abuja.",
            "sections-0-code_block": "",
            "sections-0-language": "python",
        }

        with patch("core.utils.threading.Thread", _SyncThread), \
             patch("core.utils.time.sleep", return_value=None), \
             patch("core.utils.send_resend_email", side_effect=fake_send):
            # 1. Save as draft -> 0 emails sent
            resp_draft = self.client.post("/admin/content/blogpost/add/", base_payload)
            self.assertEqual(resp_draft.status_code, 302)
            post = BlogPost.objects.get(slug="abuja-workshop-recap")
            self.assertFalse(post.published)
            self.assertIsNone(post.newsletter_notified_at)
            self.assertEqual(len(sent_calls), 0)

            # 2. Publish the post -> emails ONLY active subscribers, includes inline section preview
            section = post.sections.first()
            publish_payload = {
                **base_payload,
                "published": "on",
                "sections-INITIAL_FORMS": "1",
                "sections-0-id": str(section.pk),
                "sections-0-post": str(post.pk),
            }
            resp_pub = self.client.post(f"/admin/content/blogpost/{post.pk}/change/", publish_payload)
            self.assertEqual(resp_pub.status_code, 302)
            post.refresh_from_db()
            self.assertTrue(post.published)
            self.assertIsNotNone(post.newsletter_notified_at)

            recipients = [c["recipient_list"][0] for c in sent_calls]
            self.assertCountEqual(recipients, ["alice@example.com", "bob@example.com"])
            self.assertNotIn("unsub@example.com", recipients)
            self.assertIn("Over fifty beginners wrote their first Python web app in Abuja.", sent_calls[0]["message"])
            self.assertIn("/blog/abuja-workshop-recap/", sent_calls[0]["html_message"])

            # 3. Re-save published post to fix typo -> 0 duplicate emails
            sent_calls.clear()
            edit_payload = {**publish_payload, "title": "Abuja Workshop Recap (Updated)"}
            resp_edit = self.client.post(f"/admin/content/blogpost/{post.pk}/change/", edit_payload)
            self.assertEqual(resp_edit.status_code, 302)
            self.assertEqual(len(sent_calls), 0)

    def test_unsubscribe_from_blog_email_stops_future_blog_emails(self):
        import re
        from unittest.mock import patch
        from core.utils import send_blog_post_notification
        from .models import BlogPost

        post1 = BlogPost.objects.create(
            title="Post One",
            slug="post-one",
            excerpt="Opening lines of post one.",
            published=True,
        )
        sent_calls = []

        def fake_send(**kwargs):
            sent_calls.append(kwargs)

        with patch("core.utils.threading.Thread", _SyncThread), \
             patch("core.utils.time.sleep", return_value=None), \
             patch("core.utils.send_resend_email", side_effect=fake_send):
            send_blog_post_notification(post1, throttle_seconds=0)

        alice_call = next(c for c in sent_calls if c["recipient_list"] == ["alice@example.com"])
        match = re.search(r"(/newsletter/unsubscribe/[^\s\"']+)", alice_call["message"])
        self.assertIsNotNone(match)

        # Alice clicks unsubscribe link in blog email
        unsub_resp = self.client.get(match.group(1))
        self.assertEqual(unsub_resp.status_code, 200)
        self.sub_alice.refresh_from_db()
        self.assertFalse(self.sub_alice.is_active)

        # Next blog post goes only to Bob (not Alice or inactive)
        sent_calls.clear()
        post2 = BlogPost.objects.create(
            title="Post Two",
            slug="post-two",
            excerpt="Opening lines of post two.",
            published=True,
        )
        with patch("core.utils.threading.Thread", _SyncThread), \
             patch("core.utils.time.sleep", return_value=None), \
             patch("core.utils.send_resend_email", side_effect=fake_send):
            send_blog_post_notification(post2, throttle_seconds=0)

        recipients = [c["recipient_list"][0] for c in sent_calls]
        self.assertEqual(recipients, ["bob@example.com"])

    def test_admin_test_preview_action_does_not_stamp_or_email_subscribers(self):
        from unittest.mock import patch
        from .models import BlogPost

        self.client.login(username="blog_super", password="StrongPass123!")
        draft = BlogPost.objects.create(
            title="Upcoming Python Tricks",
            slug="upcoming-python-tricks",
            excerpt="A preview of upcoming tips.",
            published=False,
        )
        sent_calls = []

        def fake_send(**kwargs):
            sent_calls.append(kwargs)

        with patch("core.utils.send_resend_email", side_effect=fake_send):
            resp = self.client.post(
                "/admin/content/blogpost/",
                {
                    "action": "send_test_preview_to_self",
                    "_selected_action": [str(draft.pk)],
                },
            )
            self.assertEqual(resp.status_code, 302)

        draft.refresh_from_db()
        self.assertIsNone(draft.newsletter_notified_at)
        self.assertEqual(len(sent_calls), 1)
        self.assertEqual(sent_calls[0]["recipient_list"], ["super@pythonweekend.org"])
        self.assertTrue(sent_calls[0]["subject"].startswith("[PREVIEW] "))

    def test_blog_section_optional_image_renders_like_cover_image(self):
        from .models import BlogPost, BlogSection

        tmp_media = tempfile.mkdtemp(prefix="pw_blog_sec_img_")
        self.addCleanup(lambda: shutil.rmtree(tmp_media, ignore_errors=True))

        with override_settings(
            MEDIA_ROOT=tmp_media,
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            },
        ):
            post = BlogPost.objects.create(
                title="Visual Python Guide",
                slug="visual-python-guide",
                published=True,
            )
            section = BlogSection.objects.create(
                post=post,
                order=0,
                heading="Benefits of learning Python",
                body="Python makes building real projects approachable.",
                image=_make_test_image("section_pic.png"),
            )

            resp = self.client.get(f"/content/blog/{post.slug}/")
            self.assertEqual(resp.status_code, 200)
            html = resp.content.decode("utf-8")
            self.assertIn(section.image.url, html)
            self.assertIn("rounded-xl w-full object-cover max-h-80 border border-gray-200", html)
            # Section image renders after section body
            self.assertLess(
                html.index("Python makes building real projects approachable."),
                html.index(section.image.url),
            )

            # Admin form includes image preview widget & 8 MB max help text on BlogSectionInline
            self.client.login(username="blog_super", password="StrongPass123!")
            admin_resp = self.client.get(f"/admin/content/blogpost/{post.pk}/change/")
            self.assertEqual(admin_resp.status_code, 200)
            self.assertContains(admin_resp, "pw-img-preview-wrap")
            self.assertContains(admin_resp, "Max file size: 8 MB.")
            self.assertNotContains(admin_resp, "(renders as <h2>)")
            self.assertNotContains(admin_resp, "Legacy content")

    def test_created_by_hidden_for_organizers_and_home_sponsors_superadmin_only(self):
        from sponsors.models import Sponsor
        from .models import EventSponsor

        organizer = User.objects.create_user(
            "org_sponsor_user", "org_sp@example.com", "StrongPass123!", is_staff=True
        )
        sponsor_ct = ContentType.objects.get_for_model(Sponsor)
        organizer.user_permissions.add(
            *Permission.objects.filter(content_type=sponsor_ct)
        )

        # Organizer add sponsor form hides created_by dropdown
        self.client.login(username="org_sponsor_user", password="StrongPass123!")
        add_resp = self.client.get("/admin/sponsors/sponsor/add/")
        self.assertEqual(add_resp.status_code, 200)
        self.assertNotContains(add_resp, 'name="created_by"')

        # Organizer submits a new sponsor -> created_by auto-set to organizer
        post_resp = self.client.post(
            "/admin/sponsors/sponsor/add/",
            {
                "name": "Local City Coffee Sponsor",
                "website": "https://localcoffee.example.com",
                "tagline": "Fueling Abuja workshops",
                "tier": "community",
                "active": "on",
            },
        )
        self.assertEqual(post_resp.status_code, 302)
        org_sponsor = Sponsor.objects.get(name="Local City Coffee Sponsor")
        self.assertEqual(org_sponsor.created_by, organizer)

        # Superadmin creates a global sponsor
        super_sponsor = Sponsor.objects.create(
            name="Global Super Sponsor",
            tier="gold",
            active=True,
            created_by=self.superadmin,
        )

        # Attach organizer sponsor to a published event
        ev = Event.objects.create(
            title="Abuja Local Event",
            slug="abuja-local-event",
            start_date=timezone.now() + timezone.timedelta(days=10),
            end_date=timezone.now() + timezone.timedelta(days=12),
            published=True,
        )
        EventSponsor.objects.create(event=ev, sponsor=org_sponsor, order=0)

        # Home page (as public visitor) shows superadmin sponsor ONLY (not organizer sponsor)
        self.client.logout()
        home_resp = self.client.get("/")
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, "Global Super Sponsor")
        self.assertNotContains(home_resp, "Local City Coffee Sponsor")

        # Dedicated /sponsors/ page still shows BOTH sponsors
        sp_resp = self.client.get("/sponsors/")
        self.assertEqual(sp_resp.status_code, 200)
        self.assertContains(sp_resp, "Global Super Sponsor")
        self.assertContains(sp_resp, "Local City Coffee Sponsor")

        # Event page shows the organizer sponsor attached to it
        ev_resp = self.client.get(f"/content/events/{ev.slug}/")
        self.assertEqual(ev_resp.status_code, 200)
        self.assertContains(ev_resp, "Local City Coffee Sponsor")

    def test_blog_detail_section_heading_aligned_with_body(self):
        from .models import BlogPost, BlogSection

        post = BlogPost.objects.create(
            title="Why Python?",
            slug="why-python-alignment",
            published=True,
        )
        BlogSection.objects.create(
            post=post,
            order=0,
            heading="What Is Python?",
            body="Python is a high-level, general-purpose programming language.",
        )
        BlogSection.objects.create(
            post=post,
            order=1,
            heading="Why Learn Python?",
            body="It is beginner-friendly and versatile.",
        )

        resp = self.client.get(f"/content/blog/{post.slug}/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '<h2 class="font-display font-bold text-xl sm:text-2xl text-shield-navy">')
        self.assertContains(resp, "What Is Python?")
        self.assertNotContains(resp, "bg-py-blue")
        self.assertNotContains(resp, "w-1 h-6")
        self.assertNotContains(resp, "<hr")


@override_settings(ALLOWED_HOSTS=["*"])
class EventShortUrlRedirectTests(TestCase):
    def setUp(self):
        now = timezone.now()
        self.abuja_past = Event.objects.create(
            title="Python Weekend - Abuja 2025",
            slug="python-weekend-abuja-2025",
            city="FCT - Abuja",
            country="Nigeria",
            start_date=now - timezone.timedelta(days=120),
            end_date=now - timezone.timedelta(days=118),
            published=True,
        )
        self.abuja_upcoming = Event.objects.create(
            title="Python Weekend - Abuja",
            slug="python-weekend-abuja",
            city="FCT - Abuja",
            country="Nigeria",
            start_date=now + timezone.timedelta(days=30),
            end_date=now + timezone.timedelta(days=32),
            published=True,
        )
        self.lagos_draft = Event.objects.create(
            title="Python Weekend - Lagos",
            slug="python-weekend-lagos",
            city="Lagos",
            country="Nigeria",
            start_date=now + timezone.timedelta(days=45),
            end_date=now + timezone.timedelta(days=47),
            published=False,
        )

    def test_short_city_url_renders_upcoming_event_in_place(self):
        resp = self.client.get("/abuja/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Python Weekend - Abuja")
        self.assertContains(resp, 'rel="canonical"')
        self.assertContains(resp, "/content/events/python-weekend-abuja/")
        self.assertContains(resp, "pw-nav-active")

        # Without trailing slash: APPEND_SLASH redirects to /abuja/ which renders 200 directly
        resp_noslash = self.client.get("/abuja", follow=False)
        self.assertEqual(resp_noslash.status_code, 301)
        self.assertEqual(resp_noslash["Location"], "/abuja/")

    def test_exact_slug_renders_specific_edition_in_place(self):
        resp = self.client.get("/python-weekend-abuja-2025/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Python Weekend - Abuja 2025")
        self.assertContains(resp, "/content/events/python-weekend-abuja-2025/")

    def test_unpublished_event_returns_404(self):
        resp = self.client.get("/lagos/")
        self.assertEqual(resp.status_code, 404)

    def test_unknown_path_returns_404(self):
        resp = self.client.get("/nonexistent-city-xyz/")
        self.assertEqual(resp.status_code, 404)

    def test_existing_routes_still_take_priority(self):
        self.assertEqual(self.client.get("/sponsors/").status_code, 200)
        self.assertEqual(self.client.get("/contact/").status_code, 200)
        self.assertEqual(self.client.get("/events/").status_code, 302)


@override_settings(ALLOWED_HOSTS=["*"])
class EventPreviewTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._tmp_media = tempfile.mkdtemp(prefix="pw_preview_media_")

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(cls._tmp_media, ignore_errors=True)

    def setUp(self):
        self._override = override_settings(
            MEDIA_ROOT=self._tmp_media,
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            },
        )
        self._override.enable()
        self.addCleanup(self._override.disable)

        self.superadmin = User.objects.create_superuser(
            "preview_super", "psuper@example.com", "StrongPass123!"
        )
        self.owner = User.objects.create_user(
            "preview_owner", "powner@example.com", "StrongPass123!", is_staff=True
        )
        self.co_organizer = User.objects.create_user(
            "preview_coorg", "pcoorg@example.com", "StrongPass123!", is_staff=True
        )
        self.other_organizer = User.objects.create_user(
            "preview_other", "pother@example.com", "StrongPass123!", is_staff=True
        )
        self.participant = User.objects.create_user(
            "preview_part", "ppart@example.com", "StrongPass123!", is_staff=False
        )

        org_group, _ = Group.objects.get_or_create(name="Organizers")
        for model_cls in (Event, EventPhoto):
            ct = ContentType.objects.get_for_model(model_cls)
            org_group.permissions.add(*Permission.objects.filter(content_type=ct))
        for u in (self.owner, self.co_organizer, self.other_organizer):
            u.groups.add(org_group)

        now = timezone.now()
        self.draft_event = Event.objects.create(
            title="Python Weekend - Enugu Draft",
            slug="python-weekend-enugu-draft",
            workshop_type="in_person",
            start_date=now + timezone.timedelta(days=60),
            end_date=now + timezone.timedelta(days=62),
            location="",
            venue_name="",
            city="Enugu",
            country="Nigeria",
            owner=self.owner,
            published=False,
        )
        self.draft_event.co_organizers.add(self.co_organizer)

        self.published_event = Event.objects.create(
            title="Python Weekend - Kano Live",
            slug="python-weekend-kano-live",
            workshop_type="in_person",
            start_date=now + timezone.timedelta(days=30),
            end_date=now + timezone.timedelta(days=32),
            location="123 Main St",
            venue_name="Kano Tech Hub",
            city="Kano",
            country="Nigeria",
            owner=self.owner,
            published=True,
        )

    def test_owner_and_superuser_get_200_on_draft_preview(self):
        preview_url = self.draft_event.get_preview_url()
        self.assertEqual(preview_url, f"/content/events/{self.draft_event.pk}/preview/")

        # Lead organizer (owner)
        self.client.login(username="preview_owner", password="StrongPass123!")
        resp_owner = self.client.get(preview_url)
        self.assertEqual(resp_owner.status_code, 200)
        self.assertContains(resp_owner, "PREVIEW")
        self.assertContains(resp_owner, "Draft, not visible to the public")
        self.assertContains(resp_owner, "Applications open once published")
        self.assertEqual(resp_owner["X-Robots-Tag"], "noindex, nofollow")
        self.assertEqual(resp_owner["Cache-Control"], "no-store")
        self.assertNotContains(resp_owner, "Open public page")

        # Superuser
        self.client.login(username="preview_super", password="StrongPass123!")
        resp_super = self.client.get(preview_url)
        self.assertEqual(resp_super.status_code, 200)
        self.assertContains(resp_super, "PREVIEW")
        self.assertEqual(resp_super["X-Robots-Tag"], "noindex, nofollow")

    def test_co_organizer_gets_404_on_preview(self):
        self.client.login(username="preview_coorg", password="StrongPass123!")
        resp = self.client.get(self.draft_event.get_preview_url())
        self.assertEqual(resp.status_code, 404)

    def test_anonymous_redirects_to_admin_login_and_others_get_404(self):
        preview_url = self.draft_event.get_preview_url()

        # Anonymous -> redirect to /admin/login/?next=...
        resp_anon = self.client.get(preview_url)
        self.assertEqual(resp_anon.status_code, 302)
        self.assertIn(f"/admin/login/?next={preview_url}", resp_anon["Location"])

        # Participant -> 404
        self.client.login(username="preview_part", password="StrongPass123!")
        self.assertEqual(self.client.get(preview_url).status_code, 404)

        # Unrelated organizer -> 404
        self.client.login(username="preview_other", password="StrongPass123!")
        self.assertEqual(self.client.get(preview_url).status_code, 404)

    def test_public_detail_returns_404_for_draft_and_has_no_preview_banner_for_live(self):
        # Draft stays 404 publicly even for owner
        self.client.login(username="preview_owner", password="StrongPass123!")
        self.assertEqual(
            self.client.get(f"/content/events/{self.draft_event.slug}/").status_code,
            404,
        )

        # Published public page has no preview banner and no X-Robots-Tag
        self.client.logout()
        pub_resp = self.client.get(f"/content/events/{self.published_event.slug}/")
        self.assertEqual(pub_resp.status_code, 200)
        self.assertNotContains(pub_resp, 'id="event-preview-banner"')
        self.assertNotIn("X-Robots-Tag", pub_resp)

    def test_preview_works_for_published_event_with_already_live_banner(self):
        self.client.login(username="preview_owner", password="StrongPass123!")
        resp = self.client.get(self.published_event.get_preview_url())
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Already live")
        self.assertContains(resp, "Open public page")
        self.assertContains(resp, f"/content/events/{self.published_event.slug}/")

    def test_preview_renders_blank_auto_created_draft_and_hides_meeting_url(self):
        now = timezone.now()
        online_draft = Event.objects.create(
            title="Python Weekend - Online Draft",
            slug="python-weekend-online-draft",
            workshop_type="remote",
            start_date=now + timezone.timedelta(days=60),
            end_date=now + timezone.timedelta(days=62),
            meeting_url="https://meet.example.com/secret-room-xyz",
            owner=self.owner,
            published=False,
        )
        self.client.login(username="preview_owner", password="StrongPass123!")
        resp = self.client.get(online_draft.get_preview_url())
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Python Weekend - Online Draft")
        self.assertNotContains(resp, "https://meet.example.com/secret-room-xyz")

    def test_admin_preview_links_visible_to_owner_and_superuser_but_not_coorganizer(self):
        change_url = f"/admin/content/event/{self.draft_event.pk}/change/"
        preview_url = self.draft_event.get_preview_url()

        # Owner sees preview_link, object-tools preview button, Save and preview, and changelist link
        self.client.login(username="preview_owner", password="StrongPass123!")
        owner_change = self.client.get(change_url)
        self.assertEqual(owner_change.status_code, 200)
        self.assertContains(owner_change, preview_url)
        self.assertContains(owner_change, 'name="_save_and_preview"')
        owner_list = self.client.get("/admin/content/event/")
        self.assertEqual(owner_list.status_code, 200)
        self.assertContains(owner_list, preview_url)

        # Superuser sees preview links on change page, and NOT on Add form
        self.client.login(username="preview_super", password="StrongPass123!")
        super_change = self.client.get(change_url)
        self.assertEqual(super_change.status_code, 200)
        self.assertContains(super_change, preview_url)
        self.assertContains(super_change, 'name="_save_and_preview"')
        super_add = self.client.get("/admin/content/event/add/")
        self.assertEqual(super_add.status_code, 200)
        self.assertNotContains(super_add, "Preview event page")
        self.assertNotContains(super_add, 'name="_save_and_preview"')

        # Co-organizer can open the change page & list, but sees NO preview link or Save and preview button
        self.client.login(username="preview_coorg", password="StrongPass123!")
        coorg_change = self.client.get(change_url)
        self.assertEqual(coorg_change.status_code, 200)
        self.assertNotContains(coorg_change, preview_url)
        self.assertNotContains(coorg_change, 'name="_save_and_preview"')
        coorg_list = self.client.get("/admin/content/event/")
        self.assertEqual(coorg_list.status_code, 200)
        self.assertNotContains(coorg_list, preview_url)

        # Unrelated organizer cannot open the event at all
        self.client.login(username="preview_other", password="StrongPass123!")
        other_change = self.client.get(change_url)
        self.assertEqual(other_change.status_code, 302)

    def test_save_and_preview_redirects_owner_to_preview(self):
        self.client.login(username="preview_owner", password="StrongPass123!")
        change_url = f"/admin/content/event/{self.draft_event.pk}/change/"
        post_data = {
            "title": "Python Weekend - Enugu Updated",
            "slug": self.draft_event.slug,
            "tagline": "Build with Python in Enugu!",
            "start_date_0": self.draft_event.start_date.strftime("%Y-%m-%d"),
            "start_date_1": self.draft_event.start_date.strftime("%H:%M:%S"),
            "end_date_0": self.draft_event.end_date.strftime("%Y-%m-%d"),
            "end_date_1": self.draft_event.end_date.strftime("%H:%M:%S"),
            "location": "Independence Layout",
            "venue_name": "Enugu Hub",
            "city": "Enugu",
            "country": "Nigeria",
            "description": "Hands-on workshop.",
            "day1_title": "",
            "day1_schedule": "09:00 — Setup",
            "day2_title": "",
            "day2_schedule": "",
            "day3_title": "",
            "day3_schedule": "",
            "what_you_learn": "",
            "who_should_apply": "",
            "faq": "",
            "application_open": "on",
            "expected_attendees": "50",
            "custom_html": "",
            "sponsors_title": "",
            "schedule_title": "",
            "photos-TOTAL_FORMS": "0",
            "photos-INITIAL_FORMS": "0",
            "photos-MIN_NUM_FORMS": "0",
            "photos-MAX_NUM_FORMS": "1000",
            "event_coaches-TOTAL_FORMS": "0",
            "event_coaches-INITIAL_FORMS": "0",
            "event_coaches-MIN_NUM_FORMS": "0",
            "event_coaches-MAX_NUM_FORMS": "1000",
            "event_sponsors-TOTAL_FORMS": "0",
            "event_sponsors-INITIAL_FORMS": "0",
            "event_sponsors-MIN_NUM_FORMS": "0",
            "event_sponsors-MAX_NUM_FORMS": "1000",
            "_save_and_preview": "Save and preview",
        }
        resp = self.client.post(change_url, post_data)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], self.draft_event.get_preview_url())
        self.draft_event.refresh_from_db()
        self.assertEqual(self.draft_event.title, "Python Weekend - Enugu Updated")

    def test_readiness_checks_flag_missing_fields_and_pass_when_complete(self):
        from applications.models import Form
        from coach.models import Coach
        from .models import EventCoach

        # Fresh draft: only future dates pass initially
        initial = dict((label, ok) for label, ok, _ in self.draft_event.readiness_checks())
        self.assertFalse(initial["Banner image uploaded"])
        self.assertFalse(initial["Tagline and About filled in"])
        self.assertTrue(initial["Start & end dates set in the future"])
        self.assertFalse(initial["Venue name and address filled"])
        self.assertFalse(initial["Schedule Day 1 filled"])
        self.assertFalse(initial["At least one coach attached"])
        self.assertFalse(initial["Application form open & enabled"])

        # Complete all fields
        self.draft_event.image = _make_test_image("banner.png")
        self.draft_event.tagline = "Learn Python!"
        self.draft_event.description = "A weekend of coding."
        self.draft_event.venue_name = "Enugu Innovation Hub"
        self.draft_event.location = "42 Ogui Rd"
        self.draft_event.day1_schedule = "09:00 — Welcome"
        self.draft_event.application_open = True
        self.draft_event.save()

        coach = Coach.objects.create(name="Ada Coach", active=True)
        EventCoach.objects.create(event=self.draft_event, coach=coach, order=0)
        Form.objects.create(event=self.draft_event, text_header="Apply", is_open=True)

        completed = self.draft_event.readiness_checks()
        self.assertTrue(all(ok for _, ok, _ in completed))

    def test_application_form_view_does_not_leak_unpublished_draft_event(self):
        from applications.models import Form

        draft_form = Form.objects.create(
            event=self.draft_event,
            text_header="Secret Draft Form",
            is_open=True,
        )
        self.assertEqual(
            self.client.get(f"/applications/apply/{draft_form.pk}/").status_code,
            404,
        )
        self.assertEqual(
            self.client.post(f"/applications/apply/{draft_form.pk}/", {}).status_code,
            404,
        )

    def test_event_detail_displays_all_event_days_with_weekdays_and_dates(self):
        from datetime import datetime, timezone as dt_tz

        # 2-day event: Friday & Saturday (11:00 UTC -> 12:00 PM WAT, 17:00 UTC -> 6:00 PM WAT)
        fri_sat = Event.objects.create(
            title="Python Weekend - Two Days",
            slug="pw-two-days",
            city="Abuja",
            start_date=datetime(2026, 5, 15, 11, 0, tzinfo=dt_tz.utc),
            end_date=datetime(2026, 5, 16, 17, 0, tzinfo=dt_tz.utc),
            published=True,
        )
        resp2 = self.client.get(f"/content/events/{fri_sat.slug}/")
        self.assertEqual(resp2.status_code, 200)
        self.assertContains(resp2, "Friday, May 15, 2026")
        self.assertContains(resp2, "Saturday, May 16, 2026")
        self.assertNotContains(resp2, "Sunday, May 17, 2026")
        self.assertContains(resp2, 'id="time"')
        self.assertContains(resp2, "Event Time")
        self.assertEqual(len(fri_sat.event_time_rows()), 2)
        self.assertContains(resp2, "12:00 PM – 6:00 PM")

        # 3-day event: Friday, Saturday & Sunday
        fri_sun = Event.objects.create(
            title="Python Weekend - Three Days",
            slug="pw-three-days",
            city="Lagos",
            start_date=datetime(2026, 5, 15, 11, 0, tzinfo=dt_tz.utc),
            end_date=datetime(2026, 5, 17, 17, 0, tzinfo=dt_tz.utc),
            published=True,
        )
        resp3 = self.client.get(f"/content/events/{fri_sun.slug}/")
        self.assertEqual(resp3.status_code, 200)
        self.assertContains(resp3, "Friday, May 15, 2026")
        self.assertContains(resp3, "Saturday, May 16, 2026")
        self.assertContains(resp3, "Sunday, May 17, 2026")
        self.assertEqual(
            [r["day"] for r in fri_sun.event_time_rows()],
            ["Friday", "Saturday", "Sunday"],
        )
        self.assertContains(resp3, "D3")

    def test_application_form_preview_access_and_rendering(self):
        from applications.models import EventApplication, Form

        draft_form = Form.objects.create(
            event=self.draft_event,
            text_header="Apply for Enugu Draft",
            is_open=True,
        )
        preview_url = f"/applications/apply/{draft_form.pk}/preview/"

        # Anonymous -> redirect to admin login
        anon_resp = self.client.get(preview_url)
        self.assertEqual(anon_resp.status_code, 302)
        self.assertIn(f"/admin/login/?next={preview_url}", anon_resp["Location"])

        # Co-organizer -> 404
        self.client.login(username="preview_coorg", password="StrongPass123!")
        self.assertEqual(self.client.get(preview_url).status_code, 404)

        # Lead organizer (owner) -> 200 with preview banner, headers, disabled submit, and link from Event preview
        self.client.login(username="preview_owner", password="StrongPass123!")
        ev_preview = self.client.get(self.draft_event.get_preview_url())
        self.assertEqual(ev_preview.status_code, 200)
        self.assertContains(ev_preview, preview_url)
        self.assertContains(ev_preview, "Preview Application Form")

        owner_resp = self.client.get(preview_url)
        self.assertEqual(owner_resp.status_code, 200)
        self.assertContains(owner_resp, 'id="form-preview-banner"')
        self.assertContains(owner_resp, "Application Form")
        self.assertContains(owner_resp, 'aria-disabled="true"')
        self.assertEqual(owner_resp["X-Robots-Tag"], "noindex, nofollow")
        self.assertEqual(owner_resp["Cache-Control"], "no-store")

        # POST to preview does not create an EventApplication
        post_resp = self.client.post(preview_url, {})
        self.assertEqual(post_resp.status_code, 302)
        self.assertEqual(post_resp["Location"], preview_url)
        self.assertEqual(EventApplication.objects.filter(form=draft_form).count(), 0)

        # Superuser -> 200
        self.client.login(username="preview_super", password="StrongPass123!")
        self.assertEqual(self.client.get(preview_url).status_code, 200)

    def test_application_form_requires_terms_and_conditions_checkbox(self):
        from applications.models import EventApplication, Form

        live_form = Form.objects.create(
            event=self.published_event,
            text_header="Apply for Kano Live",
            is_open=True,
        )
        apply_url = f"/applications/apply/{live_form.pk}/"

        # GET renders the mandatory Terms and Conditions checkbox
        get_resp = self.client.get(apply_url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, 'name="agree_terms"')
        self.assertContains(get_resp, "Terms and Conditions")

        payload = {"website": ""}
        for q in live_form.questions.all():
            if q.is_builtin_first_name:
                payload[f"question_{q.pk}"] = "Ada"
            elif q.is_builtin_last_name:
                payload[f"question_{q.pk}"] = "Lovelace"
            elif q.is_builtin_email:
                payload[f"question_{q.pk}"] = "ada.terms@example.com"
            elif q.is_required:
                if q.question_type == "choices":
                    first_choice = next((c.strip() for c in q.choices.splitlines() if c.strip()), "Yes")
                    payload[f"question_{q.pk}"] = first_choice
                elif q.question_type == "number":
                    payload[f"question_{q.pk}"] = "25"
                elif q.question_type == "url":
                    payload[f"question_{q.pk}"] = "https://example.com"
                else:
                    payload[f"question_{q.pk}"] = "Test"

        # Submitting without checking Terms & Conditions is blocked
        bad_resp = self.client.post(apply_url, payload)
        self.assertEqual(bad_resp.status_code, 200)
        self.assertContains(
            bad_resp,
            "You must agree to the Terms and Conditions before submitting your application.",
        )
        self.assertEqual(EventApplication.objects.filter(email="ada.terms@example.com").count(), 0)

        # Submitting with Terms & Conditions checked succeeds
        ok_resp = self.client.post(apply_url, {**payload, "agree_terms": "on"})
        self.assertEqual(ok_resp.status_code, 302)
        self.assertEqual(EventApplication.objects.filter(email="ada.terms@example.com").count(), 1)
