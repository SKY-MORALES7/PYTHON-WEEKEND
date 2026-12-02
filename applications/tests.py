import re
import time

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from content.models import Event
from .models import Answer, EventApplication, Form, ParticipantProfile, Question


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

    def test_application_submission_provisions_account_and_emails_credentials(self):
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

        user = User.objects.get(email="grace@example.com")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.groups.filter(name="Participants").exists())
        self.assertTrue(user.participant_profile.must_change_password)

        created_app = EventApplication.objects.get(email="grace@example.com")
        self.assertEqual(created_app.user_id, user.pk)

        body = mail.outbox[0].body
        self.assertIn(user.username, body)
        self.assertIn("/portal/login/", body)

        password = [l for l in body.splitlines() if l.startswith("- Password:")][0].split(": ", 1)[1]
        # Log in with EMAIL (not just username) via /portal/login/
        login_resp = self.client.post("/portal/login/", {
            "username": "grace@example.com",
            "password": password,
        })
        self.assertEqual(login_resp.status_code, 302)
        self.assertEqual(login_resp["Location"], "/portal/")

        # Participant cannot access /admin/
        admin_resp = self.client.get("/admin/")
        self.assertEqual(admin_resp.status_code, 302)
        self.assertIn("/admin/login/", admin_resp["Location"])

        # Dashboard shows Pending status & security password reminder
        dash = self.client.get("/portal/")
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, "Python Weekend - Lagos")
        self.assertContains(dash, "Pending")
        self.assertContains(dash, "temporary generated password")

        # Detail page shows submitted answers
        detail = self.client.get(f"/portal/applications/{created_app.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "Build my first Python app")

        # Approve in admin -> dashboard & detail page now unlock pass & schedule
        self._approve(created_app)
        detail_after = self.client.get(f"/portal/applications/{created_app.pk}/")
        self.assertEqual(detail_after.status_code, 200)
        self.assertContains(detail_after, "Confirmed Attendee Pass")
        self.assertContains(detail_after, "Python Setup")

    def test_approval_creates_account_and_emails_credentials_for_legacy_app(self):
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
        self.assertContains(resp, "Approved")

    def test_no_account_created_on_rejection(self):
        self.app.status = "rejected"
        self.app.save()
        time.sleep(0.3)
        self.assertFalse(User.objects.filter(email="ada@example.com").exists())

    def test_existing_user_password_not_changed(self):
        User.objects.create_user("ada1", "ada@example.com", "mypassword123")
        self._approve()
        self.assertTrue(self.client.login(username="ada1", password="mypassword123"))
        self.assertIn("existing account password", mail.outbox[0].body)

    def test_dashboard_requires_login(self):
        resp = self.client.get("/applications/portal/")
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/portal/login/", resp["Location"])

        resp_root = self.client.get("/portal/")
        self.assertEqual(resp_root.status_code, 302)
        self.assertIn("/portal/login/", resp_root["Location"])

    def test_cross_user_privacy_isolated(self):
        user_a = User.objects.create_user("alice", "alice@example.com", "StrongPass123!")
        user_b = User.objects.create_user("bob", "bob@example.com", "StrongPass123!")
        app_b = EventApplication.objects.create(
            event=self.event, user=user_b, full_name="Bob Builder", email="bob@example.com", status="approved"
        )
        self.client.login(username="alice", password="StrongPass123!")
        resp = self.client.get(f"/portal/applications/{app_b.pk}/")
        self.assertEqual(resp.status_code, 404)

    def test_settings_password_change_clears_must_change_flag(self):
        user = User.objects.create_user("charlie", "charlie@example.com", "TempPass123!")
        ParticipantProfile.objects.create(user=user, must_change_password=True)
        self.client.login(username="charlie", password="TempPass123!")

        resp = self.client.post("/portal/settings/", {
            "action": "change_password",
            "old_password": "TempPass123!",
            "new_password1": "NewStrongPass99!",
            "new_password2": "NewStrongPass99!",
        })
        self.assertEqual(resp.status_code, 302)
        user.refresh_from_db()
        self.assertFalse(user.participant_profile.must_change_password)
        self.assertTrue(user.check_password("NewStrongPass99!"))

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
        self.assertContains(resp, "Participant Portal Login")

        home_resp = self.client.get("/")
        self.assertEqual(home_resp.status_code, 200)
        self.assertNotContains(home_resp, "/portal/login/")

    def test_login_page_and_logout(self):
        self.assertEqual(self.client.get("/portal/login/", follow=True).status_code, 200)
        User.objects.create_user("bob", "bob@example.com", "pw12345678!")
        self.client.login(username="bob", password="pw12345678!")
        resp = self.client.post("/applications/portal/logout/")
        self.assertEqual(resp.status_code, 302)
