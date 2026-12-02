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

    def _approve(self, app=None, portal_login_url=None):
        target = app or self.app
        before = len(mail.outbox)
        if portal_login_url:
            target._portal_login_url = portal_login_url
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

        # Approve the application -> account is created & credentials emailed with dynamic URL
        created_app = EventApplication.objects.get(email="grace@example.com")
        self._approve(
            created_app,
            portal_login_url="https://python-weekend-project-1.onrender.com/portal/login/",
        )

        user = User.objects.get(email="grace@example.com")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.groups.filter(name="Participants").exists())

        approval_mail = mail.outbox[1]
        self.assertEqual(approval_mail.to, ["grace@example.com"])
        self.assertIn(user.username, approval_mail.body)
        self.assertIn("https://python-weekend-project-1.onrender.com/portal/login/", approval_mail.body)
        self.assertTrue(approval_mail.alternatives)
        self.assertIn("Log In to Participant Portal", approval_mail.alternatives[0][0])

        password = [l for l in approval_mail.body.splitlines() if l.startswith("- Password:")][0].split(": ", 1)[1]
        # Participant can log in using EMAIL or username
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

        # Dashboard and detail page show pass, schedule, and submitted answers
        dash = self.client.get("/portal/")
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, "Python Weekend - Lagos")
        self.assertContains(dash, "Approved")

        detail = self.client.get(f"/portal/applications/{created_app.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "Confirmed Attendee Pass")
        self.assertContains(detail, "Python Setup")
        self.assertContains(detail, "Build my first Python app")

    def test_only_approved_participants_can_login_or_access_portal(self):
        # 1. Pending user cannot log in or access /portal/
        pending_user = User.objects.create_user("pending1", "pending@example.com", "StrongPass123!")
        EventApplication.objects.create(
            event=self.event, full_name="Pending User", email="pending@example.com", status="pending"
        )
        login_pending = self.client.post("/portal/login/", {
            "username": "pending1",
            "password": "StrongPass123!",
        })
        self.assertEqual(login_pending.status_code, 200)
        self.assertContains(login_pending, "approved workshop participants")

        # Even if authenticated in session (e.g. via another login), /portal/ blocks them cleanly
        self.client.force_login(pending_user)
        for path in ("/portal/", "/portal/resources/", "/portal/settings/"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 302)
            self.assertEqual(resp["Location"], "/portal/login/")
        # Opening /portal/login/ does NOT redirect loop
        self.assertEqual(self.client.get("/portal/login/").status_code, 200)

        # 2. Rejected user cannot access /portal/
        rejected_user = User.objects.create_user("rej1", "rej@example.com", "StrongPass123!")
        EventApplication.objects.create(
            event=self.event, full_name="Rejected User", email="rej@example.com", status="rejected"
        )
        self.client.force_login(rejected_user)
        self.assertEqual(self.client.get("/portal/").status_code, 302)

        # 3. Superuser without an approved application cannot enter /portal/ either (and gets clean redirect, no 500!)
        admin_user = User.objects.create_superuser("superboss", "", "SuperPass123!")
        self.client.force_login(admin_user)
        resp = self.client.get("/portal/")
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], "/portal/login/")
        self.assertEqual(self.client.get("/portal/login/").status_code, 200)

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
        self.assertContains(resp, "Approved")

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

    def test_dashboard_requires_login(self):
        resp = self.client.get("/applications/portal/")
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/portal/login/", resp["Location"])

        resp_root = self.client.get("/portal/")
        self.assertEqual(resp_root.status_code, 302)
        self.assertIn("/portal/login/", resp_root["Location"])

    def test_cross_user_privacy_isolated(self):
        User.objects.create_user("alice", "alice@example.com", "StrongPass123!")
        EventApplication.objects.create(
            event=self.event, full_name="Alice", email="alice@example.com", status="approved"
        )
        User.objects.create_user("bob", "bob@example.com", "StrongPass123!")
        app_b = EventApplication.objects.create(
            event=self.event, full_name="Bob Builder", email="bob@example.com", status="approved"
        )
        self.client.login(username="alice", password="StrongPass123!")
        resp = self.client.get(f"/portal/applications/{app_b.pk}/")
        self.assertEqual(resp.status_code, 404)

    def test_settings_password_change_and_profile_update(self):
        user = User.objects.create_user("charlie", "charlie@example.com", "TempPass123!")
        EventApplication.objects.create(
            event=self.event, full_name="Charlie", email="charlie@example.com", status="approved"
        )
        self.client.login(username="charlie", password="TempPass123!")

        resp_prof = self.client.post("/portal/settings/", {
            "action": "update_profile",
            "first_name": "Charles",
            "last_name": "Babbage",
        })
        self.assertEqual(resp_prof.status_code, 302)
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Charles")

        resp_pw = self.client.post("/portal/settings/", {
            "action": "change_password",
            "old_password": "TempPass123!",
            "new_password1": "NewStrongPass99!",
            "new_password2": "NewStrongPass99!",
        })
        self.assertEqual(resp_pw.status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.check_password("NewStrongPass99!"))

    def test_password_reset_only_emails_approved_participants(self):
        # Unapproved user should NOT get a reset email
        User.objects.create_user("unapp", "unapp@example.com", "OldPass123!")
        self.client.post("/portal/password-reset/", {"identifier": "unapp@example.com"})
        time.sleep(0.25)
        self.assertEqual(len(mail.outbox), 0)

        # Approved user DOES receive reset email and can complete reset
        user = User.objects.create_user("diana", "diana@example.com", "OldPass123!")
        EventApplication.objects.create(
            event=self.event, full_name="Diana", email="diana@example.com", status="approved"
        )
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

    def test_events_list_has_portal_button_and_detail_and_navbar_do_not(self):
        events_resp = self.client.get("/content/events/")
        self.assertEqual(events_resp.status_code, 200)
        self.assertContains(events_resp, "/portal/login/")
        self.assertContains(events_resp, "Participant Portal")
        self.assertContains(events_resp, "pw-events-portal-btn")

        detail_resp = self.client.get(f"/content/events/{self.event.slug}/")
        self.assertEqual(detail_resp.status_code, 200)
        self.assertNotContains(detail_resp, "/portal/login/")

        home_resp = self.client.get("/")
        self.assertEqual(home_resp.status_code, 200)
        self.assertNotContains(home_resp, "/portal/login/")

    def test_login_page_and_logout(self):
        self.assertEqual(self.client.get("/portal/login/", follow=True).status_code, 200)
        User.objects.create_user("bob", "bob@example.com", "pw12345678!")
        self.client.login(username="bob", password="pw12345678!")
        resp = self.client.post("/applications/portal/logout/")
        self.assertEqual(resp.status_code, 302)
