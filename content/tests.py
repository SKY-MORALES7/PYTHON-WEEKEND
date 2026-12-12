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
