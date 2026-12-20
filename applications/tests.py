import re
import time

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from content.models import Event
from .models import EventApplication, Form, Question


def _wait_for_mail(expected_count=1, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if len(mail.outbox) >= expected_count:
            return
        time.sleep(0.05)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    RESEND_API_KEY="",
    EMAIL_HOST_PASSWORD="",
    ALLOWED_HOSTS=["*"],
)
class ParticipantPortalTests(TestCase):
    def setUp(self):
        self.event = Event.objects.create(
            title="Python Weekend - Lagos",
            slug="pw-lagos",
            venue_name="Code Campus Hub",
            location="Victoria Island, Lagos",
            city="Lagos",
            country="Nigeria",
            day1_title="Install Party",
            day1_schedule="09:00 - Registration\n10:00 - Python Setup",
            day2_title="Workshop Day",
            day2_schedule="09:00 - Build AI App",
            published=True,
            start_date=timezone.now() + timezone.timedelta(days=10),
            end_date=timezone.now() + timezone.timedelta(days=12),
        )
        self.app = EventApplication.objects.create(
            event=self.event, full_name="Ada Lovelace", email="ada@example.com"
        )

    def _approve(self, app=None):
        target = app or self.app
        before = len(mail.outbox)
        target.status = "approved"
        target.save()
        _wait_for_mail(before + 1)

    def test_application_submission_does_not_create_account_until_approved(self):
        app_form = Form.objects.create(event=self.event, text_header="Apply for Lagos", is_open=True)
        q_name = app_form.questions.get(title="Full Name")
        q_email = app_form.questions.get(title="Email Address")
        q_goal = Question.objects.create(
            form=app_form, title="Why do you want to attend?", question_type="text", is_required=True, order=3
        )

        resp = self.client.post(f"/applications/apply/{app_form.pk}/", {
            f"question_{q_name.pk}": "Grace Hopper",
            f"question_{q_email.pk}": "grace@example.com",
            f"question_{q_goal.pk}": "Build my first Python app",
            "website": "",
        })
        self.assertEqual(resp.status_code, 302)
        _wait_for_mail(1)

        # No account & no credentials sent on initial submission
        self.assertFalse(User.objects.filter(email="grace@example.com").exists())
        self.assertNotIn("- Password:", mail.outbox[0].body)
        self.assertNotIn("/portal/login/", mail.outbox[0].body)

        # Now approve the application -> account is created & credentials emailed
        created_app = EventApplication.objects.get(email="grace@example.com")
        self._approve(created_app)

        user = User.objects.get(email="grace@example.com")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.groups.filter(name="Participants").exists())

        approval_body = mail.outbox[1].body
        self.assertIn(user.username, approval_body)
        self.assertIn("/portal/login/", approval_body)
        self.assertIn("temporary password", approval_body)
        self.assertTrue(user.participant_profile.must_change_password)

        password = [l for l in approval_body.splitlines() if l.startswith("- Password:")][0].split(": ", 1)[1]
        # Wrong password fails with updated message
        bad_login = self.client.post("/portal/login/", {
            "username": "grace@example.com",
            "password": "WrongPassword!",
        })
        self.assertEqual(bad_login.status_code, 200)
        self.assertContains(bad_login, "Incorrect username/email or password")

        # Email login succeeds (first-ever login shows "Welcome, Grace!" without "back")
        email_login = self.client.post("/portal/login/", {
            "username": "grace@example.com",
            "password": password,
        })
        self.assertEqual(email_login.status_code, 302)
        self.assertEqual(email_login["Location"], "/portal/")
        first_dash = self.client.get("/portal/")
        self.assertEqual(first_dash.status_code, 200)
        self.assertContains(first_dash, "Welcome, Grace!")
        self.assertNotContains(first_dash, "Welcome back, Grace!")
        self.client.logout()

        # Username login also succeeds (subsequent login shows "Welcome back, Grace!")
        login_resp = self.client.post("/portal/login/", {
            "username": user.username,
            "password": password,
        })
        self.assertEqual(login_resp.status_code, 302)
        self.assertEqual(login_resp["Location"], "/portal/")

        # Participant cannot access /admin/
        admin_resp = self.client.get("/admin/")
        self.assertEqual(admin_resp.status_code, 302)
        self.assertIn("/admin/login/", admin_resp["Location"])

        # Dashboard and detail page show pass, schedule, and calendar export
        dash = self.client.get("/portal/")
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, "Welcome back, Grace!")
        self.assertContains(dash, "You are still using your temporary default password")
        self.assertContains(dash, "Python Weekend - Lagos")
        self.assertContains(dash, "Your seat is confirmed")
        self.assertNotContains(dash, "pw-approved")
        self.assertContains(dash, "Attendee Pass")
        self.assertContains(dash, "Add to Calendar")
        self.assertNotContains(dash, "(.ics)")
        self.assertNotContains(dash, "My Dashboard")
        self.assertNotContains(dash, "My Workshop Applications")
        self.assertNotContains(dash, "Total Applications")
        self.assertNotContains(dash, "Pending Review")
        self.assertNotContains(dash, f"Application #{created_app.pk}")

        # Sidebar Attendee Pass link redirects straight to /portal/applications/<id>/
        pass_redirect = self.client.get("/portal/pass/")
        self.assertEqual(pass_redirect.status_code, 302)
        self.assertEqual(pass_redirect["Location"], f"/portal/applications/{created_app.pk}/")

        detail = self.client.get(f"/portal/applications/{created_app.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "&larr; Back</a>")
        self.assertNotContains(detail, "Back to Dashboard")
        self.assertContains(detail, "Confirmed Attendee Pass")
        self.assertNotContains(detail, "pw-approved")
        self.assertContains(detail, "Add to Calendar")
        self.assertNotContains(detail, "(.ics)")
        self.assertContains(detail, "Google Calendar")
        self.assertNotContains(detail, "My Submitted Application Answers")
        self.assertNotContains(detail, "Check-In Pass ID")
        self.assertContains(detail, "Check in at the registration desk with your")
        self.assertContains(detail, "Python Setup")

        # Per-event iCal response opens inline (for iOS/mobile Calendar sheet) and contains RFC 5545 event data
        ical_resp = self.client.get(f"/portal/applications/{created_app.pk}/ical/")
        self.assertEqual(ical_resp.status_code, 200)
        self.assertIn("text/calendar", ical_resp["Content-Type"])
        self.assertIn("inline;", ical_resp["Content-Disposition"])
        self.assertContains(ical_resp, "BEGIN:VCALENDAR")
        self.assertContains(ical_resp, "BEGIN:VEVENT")
        self.assertContains(ical_resp, "SUMMARY:Python Weekend - Lagos")

        # Learning Hub removes "Start Main Tutorial" and opens chapters inside the portal
        from tutorials.models import Tutorial, TutorialSection
        tut = Tutorial.objects.create(
            title="HTML Basics",
            slug="html-basics",
            excerpt="Learn HTML and CSS",
            resource_type="workshop_tutorial",
            estimated_minutes=15,
            published=True,
        )
        TutorialSection.objects.create(
            tutorial=tut,
            order=1,
            heading="Your First Tag",
            body="HTML uses tags to structure pages.",
            code_block="<h1>Hello Python Weekend</h1>",
            language="html",
        )
        hub = self.client.get("/portal/resources/")
        self.assertEqual(hub.status_code, 200)
        self.assertNotContains(hub, "Start Main Tutorial")
        self.assertContains(hub, "/portal/resources/html-basics/")

        tut_page = self.client.get("/portal/resources/html-basics/")
        self.assertEqual(tut_page.status_code, 200)
        self.assertContains(tut_page, "HTML Basics")
        self.assertContains(tut_page, "Your First Tag")
        self.assertContains(tut_page, "Hello Python Weekend")
        self.assertContains(tut_page, "&larr; Back</a>")

        # Changing password clears must_change_password and hides the reminder banner
        pw_change = self.client.post("/portal/settings/", {
            "action": "change_password",
            "old_password": password,
            "new_password1": "GracePersonalPass99!",
            "new_password2": "GracePersonalPass99!",
        })
        self.assertEqual(pw_change.status_code, 302)
        user.participant_profile.refresh_from_db()
        self.assertFalse(user.participant_profile.must_change_password)
        dash_after = self.client.get("/portal/")
        self.assertNotContains(dash_after, "You are still using your temporary default password")

    def test_approval_creates_account_and_emails_credentials(self):
        self._approve()
        user = User.objects.get(email="ada@example.com")
        self.assertFalse(user.is_staff)
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body
        self.assertIn(user.username, body)
        self.assertIn("/portal/login/", body)

        password = [l for l in body.splitlines() if l.startswith("- Password:")][0].split(": ", 1)[1]
        self.assertTrue(self.client.login(username=user.username, password=password))

        resp = self.client.get("/applications/portal/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Python Weekend - Lagos")
        self.assertContains(resp, "Your seat is confirmed")
        self.assertNotContains(resp, "pw-approved")

    def test_no_account_before_approval_or_on_rejection(self):
        self.app.status = "rejected"
        self.app.save()
        time.sleep(0.3)
        self.assertFalse(User.objects.filter(email="ada@example.com").exists())

    def test_existing_user_password_not_changed(self):
        User.objects.create_user("ada1", "ada@example.com", "mypassword123")
        self._approve()
        self.assertTrue(self.client.login(username="ada1", password="mypassword123"))
        self.assertIn("existing account password", mail.outbox[0].body)

    def test_superuser_can_open_portal_without_500(self):
        User.objects.create_superuser("superboss", "", "SuperPass123!")
        self.client.login(username="superboss", password="SuperPass123!")
        self.assertEqual(self.client.get("/portal/").status_code, 200)
        self.assertEqual(self.client.get("/portal/resources/").status_code, 200)
        self.assertEqual(self.client.get("/portal/settings/").status_code, 200)

    def test_dashboard_requires_login(self):
        resp = self.client.get("/applications/portal/")
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/portal/login/", resp["Location"])

        resp_root = self.client.get("/portal/")
        self.assertEqual(resp_root.status_code, 302)
        self.assertIn("/portal/login/", resp_root["Location"])

    def test_cross_user_privacy_isolated(self):
        User.objects.create_user("alice", "alice@example.com", "StrongPass123!")
        User.objects.create_user("bob", "bob@example.com", "StrongPass123!")
        app_b = EventApplication.objects.create(
            event=self.event, full_name="Bob Builder", email="bob@example.com", status="approved"
        )
        self.client.login(username="alice", password="StrongPass123!")
        resp = self.client.get(f"/portal/applications/{app_b.pk}/")
        self.assertEqual(resp.status_code, 404)

    def test_settings_password_change_and_username_update(self):
        User.objects.create_user("takenuser", "taken@example.com", "OtherPass123!")
        user = User.objects.create_user(
            "charlie", "charlie@example.com", "TempPass123!",
            first_name="Charles", last_name="Babbage",
        )
        EventApplication.objects.create(
            event=self.event, full_name="Charles Babbage", email="charlie@example.com", status="approved"
        )
        self.client.login(username="charlie", password="TempPass123!")

        # Updating username succeeds; first_name/last_name remain read-only
        resp_prof = self.client.post("/portal/settings/", {
            "action": "update_profile",
            "username": "charlie_dev",
            "first_name": "Hacked",
            "last_name": "Name",
        })
        self.assertEqual(resp_prof.status_code, 302)
        user.refresh_from_db()
        self.assertEqual(user.username, "charlie_dev")
        self.assertEqual(user.first_name, "Charles")
        self.assertEqual(user.last_name, "Babbage")

        # Duplicate username (case-insensitive) is rejected
        resp_dup = self.client.post("/portal/settings/", {
            "action": "update_profile",
            "username": "TakenUser",
        })
        self.assertEqual(resp_dup.status_code, 200)
        self.assertContains(resp_dup, "already taken")
        user.refresh_from_db()
        self.assertEqual(user.username, "charlie_dev")

        # Invalid username with spaces is rejected
        resp_bad = self.client.post("/portal/settings/", {
            "action": "update_profile",
            "username": "bad name!",
        })
        self.assertEqual(resp_bad.status_code, 200)
        self.assertContains(resp_bad, "Username may only contain")

        # Future approval email uses the updated username
        second_event = Event.objects.create(
            title="Python Weekend - Abuja",
            slug="pw-abuja",
            published=True,
            start_date=timezone.now() + timezone.timedelta(days=20),
            end_date=timezone.now() + timezone.timedelta(days=22),
        )
        second_app = EventApplication.objects.create(
            event=second_event, full_name="Charles Babbage", email="charlie@example.com"
        )
        self._approve(second_app)
        self.assertIn("charlie_dev", mail.outbox[-1].body)

        resp_pw = self.client.post("/portal/settings/", {
            "action": "change_password",
            "old_password": "TempPass123!",
            "new_password1": "NewStrongPass99!",
            "new_password2": "NewStrongPass99!",
        })
        self.assertEqual(resp_pw.status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.check_password("NewStrongPass99!"))

        # Avatar initials fallback -> upload photo -> remove photo
        import io
        import shutil
        import tempfile
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        tmp_media = tempfile.mkdtemp(prefix="pw_avatar_test_")
        self.addCleanup(lambda: shutil.rmtree(tmp_media, ignore_errors=True))
        with override_settings(
            MEDIA_ROOT=tmp_media,
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            },
        ):
            before_avatar = self.client.get("/portal/")
            self.assertEqual(before_avatar.status_code, 200)
            self.assertContains(before_avatar, '<span class="pw-avatar-initials">CB</span>')

            buf = io.BytesIO()
            Image.new("RGB", (80, 80), color=(75, 139, 190)).save(buf, format="PNG")
            avatar_file = SimpleUploadedFile("avatar.png", buf.getvalue(), content_type="image/png")

            upload_resp = self.client.post("/portal/settings/", {
                "action": "update_avatar",
                "avatar": avatar_file,
            })
            self.assertEqual(upload_resp.status_code, 302)

            after_upload = self.client.get("/portal/")
            self.assertEqual(after_upload.status_code, 200)
            self.assertContains(after_upload, 'class="pw-avatar-img"')
            self.assertNotContains(after_upload, '<span class="pw-avatar-initials">CB</span>')

            remove_resp = self.client.post("/portal/settings/", {"action": "remove_avatar"})
            self.assertEqual(remove_resp.status_code, 302)

            after_remove = self.client.get("/portal/")
            self.assertEqual(after_remove.status_code, 200)
            self.assertContains(after_remove, '<span class="pw-avatar-initials">CB</span>')

    def test_password_reset_flow(self):
        user = User.objects.create_user("diana", "diana@example.com", "OldPass123!")
        resp = self.client.post("/portal/password-reset/", {"identifier": "diana@example.com"})
        self.assertEqual(resp.status_code, 200)
        _wait_for_mail(1)
        body = mail.outbox[0].body
        match = re.search(r"(/applications/portal/password-reset/[^\s]+)", body)
        self.assertIsNotNone(match)
        reset_path = match.group(1)

        confirm = self.client.post(reset_path, {
            "new_password1": "BrandNewPass99!",
            "new_password2": "BrandNewPass99!",
        })
        self.assertEqual(confirm.status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.check_password("BrandNewPass99!"))

    def test_event_page_has_portal_login_button_and_navbar_does_not(self):
        resp = self.client.get(f"/content/events/{self.event.slug}/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "/portal/login/")
        self.assertContains(resp, "pw-portal-btn-card")

        home_resp = self.client.get("/")
        self.assertEqual(home_resp.status_code, 200)
        self.assertNotContains(home_resp, "/portal/login/")

    def test_login_page_and_logout(self):
        self.assertEqual(self.client.get("/portal/login/", follow=True).status_code, 200)
        User.objects.create_user("bob", "bob@example.com", "pw12345678!")
        self.client.login(username="bob", password="pw12345678!")
        resp = self.client.post("/applications/portal/logout/")
        self.assertEqual(resp.status_code, 302)

    def test_resend_http_api_payload_and_sync_delivery(self):
        import json
        from unittest.mock import MagicMock, patch
        from core.utils import send_resend_email

        fake_resp = MagicMock()
        fake_resp.read.return_value = b'{"id": "re_msg_001"}'
        fake_resp.__enter__.return_value = fake_resp

        with override_settings(
            RESEND_API_KEY='"re_test_key_123"',
            DEFAULT_FROM_EMAIL='"Python Weekend <hello@pythonweekend.org>"',
            EMAIL_ENABLED=True,
        ):
            with patch("urllib.request.urlopen", return_value=fake_resp) as mock_open:
                res = send_resend_email(
                    subject="Approved!",
                    message="Plain text",
                    from_email='"Python Weekend <hello@pythonweekend.org>"',
                    recipient_list=["ada@example.com"],
                    html_message="<p>Approved</p>",
                )
                self.assertIn("re_msg_001", res)
                req = mock_open.call_args[0][0]
                self.assertEqual(req.full_url, "https://api.resend.com/emails")
                self.assertEqual(req.get_header("Authorization"), "Bearer re_test_key_123")
                payload = json.loads(req.data.decode("utf-8"))
                self.assertEqual(payload["from"], "Python Weekend <hello@pythonweekend.org>")
                self.assertEqual(payload["to"], ["ada@example.com"])
                self.assertEqual(payload["html"], "<p>Approved</p>")

            # Also verify EventApplication.send_status_email(sync=True) calls Resend HTTPS API directly
            self.app.status = "approved"
            self.app._portal_login_url = "https://python-weekend-project-1.onrender.com/portal/login/"
            with patch("urllib.request.urlopen", return_value=fake_resp) as mock_open2:
                self.app.send_status_email(sync=True)
                self.assertTrue(mock_open2.called)
                payload2 = json.loads(mock_open2.call_args[0][0].data.decode("utf-8"))
                self.assertIn("https://python-weekend-project-1.onrender.com/portal/login/", payload2["text"])
                self.assertIn("Log In to Participant Portal", payload2["html"])

    def test_portal_notifications_targeting_unread_badge_and_superadmin_only(self):
        from .models import PortalNotification

        other_event = Event.objects.create(
            title="Python Weekend - Abuja",
            slug="pw-abuja-notif",
            published=True,
            start_date=timezone.now() + timezone.timedelta(days=15),
            end_date=timezone.now() + timezone.timedelta(days=17),
        )
        alice = User.objects.create_user("alice_n", "alice_n@example.com", "StrongPass123!")
        bob = User.objects.create_user("bob_n", "bob_n@example.com", "StrongPass123!")
        EventApplication.objects.create(
            event=self.event, full_name="Alice Lagos", email="alice_n@example.com", status="approved"
        )
        EventApplication.objects.create(
            event=other_event, full_name="Bob Abuja", email="bob_n@example.com", status="approved"
        )

        # Create notifications for all 3 audiences + 1 inactive
        PortalNotification.objects.create(
            title="Global Welcome", message="Welcome everyone!", audience="all", level="info", is_active=True
        )
        PortalNotification.objects.create(
            title="Lagos Venue Update", message="Meet at Gate B.", audience="event", event=self.event, level="urgent", is_active=True
        )
        PortalNotification.objects.create(
            title="Direct Note for Bob", message="Hi Bob!", audience="user", recipient=bob, level="update", is_active=True
        )
        PortalNotification.objects.create(
            title="Hidden Draft", message="Not live", audience="all", is_active=False
        )

        # Alice should see 2 unread (Global + Lagos), NOT Bob's note or Hidden Draft
        self.client.login(username="alice_n", password="StrongPass123!")
        alice_home = self.client.get("/portal/")
        self.assertEqual(alice_home.status_code, 200)
        self.assertContains(alice_home, '<span class="pw-bell-badge" id="pw-bell-count">2</span>')
        self.assertContains(alice_home, '<span class="pw-nav-badge">2</span>')

        # Opening /portal/notifications/ displays items as NEW and auto-marks them read (Option B)
        alice_inbox = self.client.get("/portal/notifications/")
        self.assertEqual(alice_inbox.status_code, 200)
        self.assertContains(alice_inbox, "Global Welcome")
        self.assertContains(alice_inbox, "Lagos Venue Update")
        self.assertContains(alice_inbox, "2 New Updates")
        self.assertNotContains(alice_inbox, "Direct Note for Bob")
        self.assertNotContains(alice_inbox, "Hidden Draft")

        # Next load for Alice has 0 unread (bell badge gone)
        alice_home_after = self.client.get("/portal/")
        self.assertNotContains(alice_home_after, 'id="pw-bell-count"')

        # Bob independently still has 2 unread (Global + Direct Note), NOT Lagos update
        self.client.login(username="bob_n", password="StrongPass123!")
        bob_home = self.client.get("/portal/")
        self.assertContains(bob_home, '<span class="pw-bell-badge" id="pw-bell-count">2</span>')
        bob_inbox = self.client.get("/portal/notifications/")
        self.assertContains(bob_inbox, "Global Welcome")
        self.assertContains(bob_inbox, "Direct Note for Bob")
        self.assertNotContains(bob_inbox, "Lagos Venue Update")

        # Superadmin-only enforcement in Django Admin
        org = User.objects.create_user("org_notif", "orgn@example.com", "StrongPass123!", is_staff=True)
        User.objects.create_superuser("super_notif", "supern@example.com", "StrongPass123!")
        self.client.login(username="org_notif", password="StrongPass123!")
        self.assertEqual(self.client.get("/admin/applications/portalnotification/").status_code, 403)
        self.client.login(username="super_notif", password="StrongPass123!")
        self.assertEqual(self.client.get("/admin/applications/portalnotification/").status_code, 200)

    def test_browser_timezone_middleware_and_africa_lagos_fallback(self):
        from datetime import datetime, timezone as dt_timezone

        tz_event = Event.objects.create(
            title="Python Weekend - Timezone Check",
            slug="pw-tz-check",
            published=True,
            start_date=datetime(2026, 12, 18, 8, 0, tzinfo=dt_timezone.utc),  # 09:00 WAT / 03:00 EST
            end_date=datetime(2026, 12, 18, 14, 0, tzinfo=dt_timezone.utc),   # 15:00 WAT / 09:00 EST
        )

        # 1. Default fallback (no pw_tz cookie): Africa/Lagos (UTC+1 year-round, WAT)
        resp_default = self.client.get(f"/content/events/{tz_event.slug}/")
        self.assertEqual(resp_default.status_code, 200)
        self.assertContains(resp_default, "9:00 AM – 3:00 PM WAT")

        # 2. Visitor/Admin in America (pw_tz=America%2FNew_York): converts to 3:00 AM – 9:00 AM EST
        self.client.cookies["pw_tz"] = "America%2FNew_York"
        resp_us = self.client.get(f"/content/events/{tz_event.slug}/")
        self.assertEqual(resp_us.status_code, 200)
        self.assertContains(resp_us, "3:00 AM – 9:00 AM EST")

        # 3. Malicious or unknown cookie value safely falls back to Africa/Lagos without 500
        self.client.cookies["pw_tz"] = "../../etc/passwd"
        resp_invalid = self.client.get(f"/content/events/{tz_event.slug}/")
        self.assertEqual(resp_invalid.status_code, 200)
        self.assertContains(resp_invalid, "9:00 AM – 3:00 PM WAT")

    def test_online_vs_in_person_meeting_url_locking_and_portal_rendering(self):
        from django.core.exceptions import ValidationError
        from content.admin import EventAdminForm
        from .models import OrganizerApplication

        # 1. Approving a Remote organizer application sets workshop_type="remote" on the draft Event
        org_app = OrganizerApplication.objects.create(
            lead_first_name="Maya",
            lead_last_name="Lin",
            lead_email="maya_remote@example.com",
            team_members=[{"first_name": "Zainab", "last_name": "Bello", "email": "zainab_co@example.com"}],
            prerequisites_confirmed=True,
            workshop_type="remote",
            expected_attendees=40,
            commitment_signed=True,
            target_country="Nigeria",
            target_state="Lagos",
        )
        before_mail = len(mail.outbox)
        org_app.status = "approved"
        org_app.save()
        _wait_for_mail(before_mail + 2)

        for org_msg in mail.outbox[before_mail:before_mail + 2]:
            self.assertIn("please log in and change your password", org_msg.body.lower())
            self.assertTrue(
                any("please log in and change your password" in alt[0].lower() for alt in org_msg.alternatives)
            )

        online_event = Event.objects.get(owner__email="maya_remote@example.com")
        self.assertEqual(online_event.slug, "python-weekend-lagos")
        self.assertEqual(online_event.workshop_type, "remote")
        self.assertTrue(online_event.is_online)
        online_event.published = True
        online_event.save()

        # 2. In-Person EventAdminForm disables meeting_url (keeping physical fields enabled),
        #    while Online EventAdminForm disables location, venue_name, latitude, and longitude.
        in_person_form = EventAdminForm(instance=self.event)
        self.assertTrue(in_person_form.fields["meeting_url"].disabled)
        for phys_field in ("location", "venue_name", "latitude", "longitude"):
            self.assertFalse(in_person_form.fields[phys_field].disabled)

        online_form = EventAdminForm(instance=online_event)
        self.assertFalse(online_form.fields["meeting_url"].disabled)
        for phys_field in ("location", "venue_name", "latitude", "longitude"):
            self.assertTrue(online_form.fields[phys_field].disabled)

        self.event.meeting_url = "https://zoom.us/j/123456789"
        with self.assertRaises(ValidationError):
            self.event.clean()
        self.event.meeting_url = ""

        online_event.venue_name = "Physical Hall"
        with self.assertRaises(ValidationError):
            online_event.clean()
        online_event.venue_name = ""

        # 3. In-Person attendee pass & home card NEVER render online button or pending link text
        participant = User.objects.create_user(
            "tunde", "tunde@example.com", "StrongPass123!", first_name="Tunde"
        )
        in_person_app = EventApplication.objects.create(
            event=self.event, full_name="Tunde Bakare", email="tunde@example.com", status="approved"
        )
        self.client.login(username="tunde", password="StrongPass123!")
        dash_ip = self.client.get("/portal/")
        self.assertNotContains(dash_ip, "Join Online Workshop")
        self.assertNotContains(dash_ip, "Meeting link will appear here")

        pass_ip = self.client.get(f"/portal/applications/{in_person_app.pk}/")
        self.assertContains(pass_ip, "Find Venue on Maps")
        self.assertNotContains(pass_ip, "Join Online Workshop")
        self.assertNotContains(pass_ip, "Meeting link will appear here")

        # 4. Online event WITHOUT meeting_url yet -> shows pending message, hides map directions
        online_app = EventApplication.objects.create(
            event=online_event, full_name="Tunde Bakare", email="tunde@example.com", status="approved"
        )
        pass_online_pending = self.client.get(f"/portal/applications/{online_app.pk}/")
        self.assertContains(pass_online_pending, "Meeting link will appear here before the workshop starts")
        self.assertNotContains(pass_online_pending, "Find Venue on Maps")
        self.assertNotContains(pass_online_pending, "Get Venue Directions")

        # 5. Online event WITH meeting_url -> shows Join Online Workshop in portal & iCal, hidden on public page
        secret_meet_url = "https://meet.google.com/abc-defg-hij"
        online_event.meeting_url = secret_meet_url
        online_event.save()

        dash_online = self.client.get("/portal/")
        self.assertContains(dash_online, "Join Online Workshop")
        self.assertContains(dash_online, secret_meet_url)

        pass_online_ready = self.client.get(f"/portal/applications/{online_app.pk}/")
        self.assertContains(pass_online_ready, "Join Online Workshop")
        self.assertContains(pass_online_ready, secret_meet_url)
        self.assertNotContains(pass_online_ready, "Find Venue on Maps")

        ical_online = self.client.get(f"/portal/applications/{online_app.pk}/ical/")
        self.assertContains(ical_online, secret_meet_url)

        public_online = self.client.get(f"/content/events/{online_event.slug}/")
        self.assertEqual(public_online.status_code, 200)
        self.assertContains(public_online, "Online Workshop Access")
        self.assertNotContains(public_online, secret_meet_url)
        self.assertNotContains(public_online, "Get Directions")

    def test_terms_and_privacy_pages_reflect_recent_features(self):
        terms_resp = self.client.get("/terms/")
        self.assertEqual(terms_resp.status_code, 200)
        self.assertContains(terms_resp, "Participant Portal Accounts and Attendee Passes")
        self.assertContains(terms_resp, "Online Workshop Links and Virtual Session Conduct")

        privacy_resp = self.client.get("/privacy/")
        self.assertEqual(privacy_resp.status_code, 200)
        self.assertContains(privacy_resp, "Functional Timezone Cookie (pw_tz)")
        self.assertContains(privacy_resp, "Participant Portal Accounts")

    def test_questions_auto_numbered_with_builtin_name_and_email_first(self):
        app_form = Form.objects.create(event=self.event, text_header="Apply for Lagos", is_open=True)

        # Built-in questions are created as #1 and #2
        self.assertEqual(
            list(app_form.questions.values_list("title", "order")),
            [("Full Name", 1), ("Email Address", 2)],
        )

        # Custom questions added with default order=0 are auto-numbered #3, #4 in creation order
        Question.objects.create(form=app_form, title="Which laptop do you use?", question_type="text")
        Question.objects.create(form=app_form, title="Have you attended an event before?", question_type="text")
        self.assertEqual(
            list(app_form.questions.values_list("title", "order")),
            [
                ("Full Name", 1),
                ("Email Address", 2),
                ("Which laptop do you use?", 3),
                ("Have you attended an event before?", 4),
            ],
        )

        # Even a custom question that tries to claim order 1 cannot jump ahead of built-ins
        Question.objects.create(form=app_form, title="Pushy question", question_type="text", order=1)
        titles = list(app_form.questions.values_list("title", flat=True))
        self.assertEqual(titles[:2], ["Full Name", "Email Address"])
        self.assertEqual(titles[-1], "Pushy question")

        # Deleting a custom question closes the numbering gap
        app_form.questions.get(title="Which laptop do you use?").delete()
        self.assertEqual(
            list(app_form.questions.values_list("order", flat=True)),
            [1, 2, 3, 4],
        )

        # Public form renders Full Name and Email first
        from .forms import DynamicApplicationForm
        labels = [f.label for f in DynamicApplicationForm(application_form=app_form)]
        self.assertEqual(labels[:2], ["Full Name", "Email Address"])

    def test_organizer_and_coorganizer_blocked_from_applying_to_own_event_only(self):
        lead_org = User.objects.create_user(
            "lead_org", "lead@example.com", "StrongPass123!", is_staff=True
        )
        co_org = User.objects.create_user(
            "co_org", "coorg@example.com", "StrongPass123!", is_staff=True
        )
        self.event.owner = lead_org
        self.event.save()
        self.event.co_organizers.add(co_org)

        own_form = Form.objects.create(event=self.event, text_header="Apply for Lagos", is_open=True)
        q_name = own_form.questions.get(title="Full Name")
        q_email = own_form.questions.get(title="Email Address")

        # 1. Lead organizer submitting their own event form (logged out) is blocked
        resp_lead = self.client.post(
            f"/applications/apply/{own_form.pk}/",
            {
                f"question_{q_name.pk}": "Lead Organizer",
                f"question_{q_email.pk}": "LEAD@example.com",
                "website": "",
            },
            follow=True,
        )
        self.assertContains(resp_lead, "cannot apply as a participant for your own event")
        self.assertFalse(EventApplication.objects.filter(event=self.event, email__iexact="lead@example.com").exists())

        # 2. Co-organizer submitting their own event form (logged out) is blocked
        resp_co = self.client.post(
            f"/applications/apply/{own_form.pk}/",
            {
                f"question_{q_name.pk}": "Co Organizer",
                f"question_{q_email.pk}": "coorg@example.com",
                "website": "",
            },
            follow=True,
        )
        self.assertContains(resp_co, "cannot apply as a participant for your own event")
        self.assertFalse(EventApplication.objects.filter(event=self.event, email__iexact="coorg@example.com").exists())

        # 3. Logged-in co-organizer using an alternate email on their own event is also blocked
        self.client.login(username="co_org", password="StrongPass123!")
        resp_co_alt = self.client.post(
            f"/applications/apply/{own_form.pk}/",
            {
                f"question_{q_name.pk}": "Co Org Alt",
                f"question_{q_email.pk}": "coorg_alt@example.com",
                "website": "",
            },
            follow=True,
        )
        self.assertContains(resp_co_alt, "cannot apply as a participant for your own event")
        self.assertFalse(EventApplication.objects.filter(event=self.event, email__iexact="coorg_alt@example.com").exists())

        # 4. Applying to a DIFFERENT organizer's event is still allowed
        other_owner = User.objects.create_user("other_org", "other@example.com", "StrongPass123!", is_staff=True)
        other_event = Event.objects.create(
            title="Python Weekend - Enugu",
            slug="pw-enugu",
            owner=other_owner,
            published=True,
            start_date=timezone.now() + timezone.timedelta(days=25),
            end_date=timezone.now() + timezone.timedelta(days=27),
        )
        other_form = Form.objects.create(event=other_event, text_header="Apply for Enugu", is_open=True)
        oq_name = other_form.questions.get(title="Full Name")
        oq_email = other_form.questions.get(title="Email Address")

        resp_other = self.client.post(
            f"/applications/apply/{other_form.pk}/",
            {
                f"question_{oq_name.pk}": "Co Organizer",
                f"question_{oq_email.pk}": "coorg@example.com",
                "website": "",
            },
        )
        self.assertEqual(resp_other.status_code, 302)
        self.assertTrue(EventApplication.objects.filter(event=other_event, email__iexact="coorg@example.com").exists())

    def test_superadmin_can_delete_event_and_form_while_builtin_questions_stay_protected(self):
        from django.contrib.admin.sites import site as admin_site
        from django.test import RequestFactory
        from .models import Answer, PortalNotification

        superuser = User.objects.create_superuser("super_del", "superdel@example.com", "StrongPass123!")
        self.client.login(username="super_del", password="StrongPass123!")

        # 1. Deleting an Event via bulk action (delete_selected) on /admin/content/event/
        ev_bulk = Event.objects.create(
            title="Python Weekend - Bulk Delete Test",
            slug="pw-bulk-delete",
            published=True,
            start_date=timezone.now() + timezone.timedelta(days=30),
            end_date=timezone.now() + timezone.timedelta(days=32),
        )
        bulk_form = Form.objects.create(event=ev_bulk, text_header="Apply Bulk", is_open=True)
        bulk_q_name = bulk_form.questions.get(title="Full Name")
        bulk_q_custom = Question.objects.create(form=bulk_form, title="Favorite editor?", question_type="text")
        bulk_app = EventApplication.objects.create(
            event=ev_bulk, form=bulk_form, full_name="Test Applicant", email="bulk@example.com"
        )
        Answer.objects.create(application=bulk_app, question=bulk_q_name, applicant_email="bulk@example.com", answer="Test Applicant")
        Answer.objects.create(application=bulk_app, question=bulk_q_custom, applicant_email="bulk@example.com", answer="VS Code")
        PortalNotification.objects.create(
            title="Bulk Event Notice", message="Hello", audience="event", event=ev_bulk, is_active=True
        )

        bulk_confirm = self.client.post(
            "/admin/content/event/",
            {"action": "delete_selected", "_selected_action": [str(ev_bulk.pk)]},
        )
        self.assertEqual(bulk_confirm.status_code, 200)
        self.assertContains(bulk_confirm, "Are you sure you want to delete")
        self.assertContains(bulk_confirm, 'name="post" value="yes"')
        self.assertNotContains(bulk_confirm, "Cannot delete event")
        self.assertNotContains(bulk_confirm, "doesn&#x27;t have permission")

        bulk_exec = self.client.post(
            "/admin/content/event/",
            {"action": "delete_selected", "_selected_action": [str(ev_bulk.pk)], "post": "yes"},
        )
        self.assertEqual(bulk_exec.status_code, 302)
        self.assertFalse(Event.objects.filter(pk=ev_bulk.pk).exists())
        self.assertFalse(Form.objects.filter(pk=bulk_form.pk).exists())
        self.assertFalse(Question.objects.filter(form_id=bulk_form.pk).exists())
        self.assertFalse(EventApplication.objects.filter(pk=bulk_app.pk).exists())

        # 2. Deleting a single Event via /admin/content/event/<pk>/delete/
        ev_single = Event.objects.create(
            title="Python Weekend - Single Delete Test",
            slug="pw-single-delete",
            published=True,
            start_date=timezone.now() + timezone.timedelta(days=35),
            end_date=timezone.now() + timezone.timedelta(days=37),
        )
        single_form = Form.objects.create(event=ev_single, text_header="Apply Single", is_open=True)

        single_confirm = self.client.get(f"/admin/content/event/{ev_single.pk}/delete/")
        self.assertEqual(single_confirm.status_code, 200)
        self.assertContains(single_confirm, "Are you sure you want to delete")
        self.assertContains(single_confirm, 'name="post" value="yes"')
        self.assertNotContains(single_confirm, "Cannot delete event")

        single_exec = self.client.post(f"/admin/content/event/{ev_single.pk}/delete/", {"post": "yes"})
        self.assertEqual(single_exec.status_code, 302)
        self.assertFalse(Event.objects.filter(pk=ev_single.pk).exists())
        self.assertFalse(Form.objects.filter(pk=single_form.pk).exists())

        # 3. Deleting a Form directly (single delete & bulk action) also cascades to its built-in questions
        form_single = Form.objects.create(event=self.event, text_header="Form Single Delete", is_open=True)
        form_confirm = self.client.get(f"/admin/applications/form/{form_single.pk}/delete/")
        self.assertEqual(form_confirm.status_code, 200)
        self.assertContains(form_confirm, "Are you sure you want to delete")
        self.assertContains(form_confirm, 'name="post" value="yes"')

        form_exec = self.client.post(f"/admin/applications/form/{form_single.pk}/delete/", {"post": "yes"})
        self.assertEqual(form_exec.status_code, 302)
        self.assertFalse(Form.objects.filter(pk=form_single.pk).exists())

        form_bulk = Form.objects.create(event=self.event, text_header="Form Bulk Delete", is_open=True)
        form_bulk_exec = self.client.post(
            "/admin/applications/form/",
            {"action": "delete_selected", "_selected_action": [str(form_bulk.pk)], "post": "yes"},
        )
        self.assertEqual(form_bulk_exec.status_code, 302)
        self.assertFalse(Form.objects.filter(pk=form_bulk.pk).exists())

        # 4. Built-in Full Name & Email Address questions remain protected from direct deletion in Questions admin
        protected_form = Form.objects.create(event=self.event, text_header="Protected Questions Form", is_open=True)
        q_name = protected_form.questions.get(title="Full Name")
        q_email = protected_form.questions.get(title="Email Address")
        custom_q1 = Question.objects.create(form=protected_form, title="Custom Q1", question_type="text")
        custom_q2 = Question.objects.create(form=protected_form, title="Custom Q2", question_type="text")

        self.assertEqual(self.client.get(f"/admin/applications/question/{q_name.pk}/delete/").status_code, 403)
        self.assertEqual(self.client.get(f"/admin/applications/question/{q_email.pk}/delete/").status_code, 403)

        q_change = self.client.get(f"/admin/applications/question/{q_name.pk}/change/")
        self.assertEqual(q_change.status_code, 200)
        self.assertNotContains(q_change, f"/admin/applications/question/{q_name.pk}/delete/")

        q_bulk_blocked = self.client.post(
            "/admin/applications/question/",
            {"action": "delete_selected", "_selected_action": [str(q_name.pk)]},
        )
        self.assertEqual(q_bulk_blocked.status_code, 200)
        self.assertContains(q_bulk_blocked, "Cannot delete Question")
        self.assertTrue(Question.objects.filter(pk=q_name.pk).exists())

        # Direct call without resolver_match defaults to protected
        rf_req = RequestFactory().get("/admin/applications/question/")
        rf_req.user = superuser
        self.assertFalse(admin_site._registry[Question].has_delete_permission(rf_req, q_name))

        # Custom question can still be deleted directly and resequences remaining questions
        custom_confirm = self.client.get(f"/admin/applications/question/{custom_q1.pk}/delete/")
        self.assertEqual(custom_confirm.status_code, 200)
        self.assertContains(custom_confirm, "Are you sure you want to delete")
        self.assertContains(custom_confirm, 'name="post" value="yes"')

        custom_exec = self.client.post(f"/admin/applications/question/{custom_q1.pk}/delete/", {"post": "yes"})
        self.assertEqual(custom_exec.status_code, 302)
        self.assertFalse(Question.objects.filter(pk=custom_q1.pk).exists())
        custom_q2.refresh_from_db()
        self.assertEqual(custom_q2.order, 3)


class LeadOrganizerOnlyApprovalTests(TestCase):
    """Approving an OrganizerApplication grants backend credentials ONLY to the Lead Organizer."""

    def test_approval_provisions_only_lead_and_notifies_co_organizers_without_credentials(self):
        from unittest.mock import patch
        from django.contrib.admin.sites import AdminSite
        from django.test import RequestFactory
        from content.admin import EventAdmin
        from .models import OrganizerApplication

        class SyncThread:
            def __init__(self, target=None, args=(), kwargs=None, daemon=None):
                self._target = target
                self._args = args
                self._kwargs = kwargs or {}

            def start(self):
                if self._target:
                    self._target(*self._args, **self._kwargs)

        sent = []

        def fake_send(subject, message, from_email, recipient_list, html_message=None, **kwargs):
            sent.append({
                "subject": subject,
                "message": message,
                "recipients": list(recipient_list),
                "html": html_message or "",
            })

        app = OrganizerApplication.objects.create(
            lead_first_name="Chidi",
            lead_last_name="Okonkwo",
            lead_email="chidi.lead@example.com",
            team_members=[
                {"first_name": "Amina", "last_name": "Bello", "email": "amina.co@example.com"},
            ],
            prerequisites_confirmed=True,
            workshop_type="in_person",
            expected_attendees=50,
            commitment_signed=True,
            has_organized_before=False,
            target_country="Nigeria",
            target_state="Lagos",
        )

        with patch("threading.Thread", SyncThread), patch("core.utils.send_resend_email", side_effect=fake_send):
            app.status = "approved"
            app.save()

        lead_user = User.objects.get(email="chidi.lead@example.com")
        self.assertTrue(lead_user.is_staff)
        self.assertFalse(lead_user.is_superuser)
        self.assertTrue(lead_user.groups.filter(name="Organizers").exists())
        self.assertFalse(User.objects.filter(email="amina.co@example.com").exists())

        event = Event.objects.get(owner=lead_user)
        self.assertEqual(event.co_organizers.count(), 0)

        self.assertEqual(len(sent), 2)
        lead_mail = [m for m in sent if m["recipients"] == ["chidi.lead@example.com"]][0]
        self.assertIn("/admin/", lead_mail["message"])
        self.assertIn(f"Username: {lead_user.username}", lead_mail["message"])
        self.assertIn("Password: admin", lead_mail["message"])

        co_mail = [m for m in sent if m["recipients"] == ["amina.co@example.com"]][0]
        self.assertIn("Backend access has been given to the Lead Organizer of this event", co_mail["message"])
        self.assertIn("Chidi Okonkwo", co_mail["message"])
        self.assertIn("chidi.lead@example.com", co_mail["message"])
        self.assertNotIn("/admin/", co_mail["message"])
        self.assertNotIn("Password:", co_mail["message"])

        # EventAdmin hides co_organizers from regular Organizers, keeps it for Superadmins
        rf = RequestFactory()
        ev_admin = EventAdmin(Event, AdminSite())

        org_req = rf.get("/admin/content/event/")
        org_req.user = lead_user
        org_fields = [f for _, opts in ev_admin.get_fieldsets(org_req, event) for f in opts["fields"]]
        self.assertNotIn("co_organizers", org_fields)

        superuser = User.objects.create_superuser("super_check", "super@example.com", "pw123456")
        super_req = rf.get("/admin/content/event/")
        super_req.user = superuser
        super_fields = [f for _, opts in ev_admin.get_fieldsets(super_req, event) for f in opts["fields"]]
        self.assertIn("co_organizers", super_fields)
