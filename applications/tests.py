import time

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from content.models import Event
from .models import EventApplication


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
            start_date=timezone.now() + timezone.timedelta(days=10),
            end_date=timezone.now() + timezone.timedelta(days=12),
        )
        self.app = EventApplication.objects.create(
            event=self.event, full_name="Ada Lovelace", email="ada@example.com"
        )

    def _approve(self):
        self.app.status = "approved"
        self.app.save()
        for _ in range(50):
            if mail.outbox:
                break
            time.sleep(0.1)

    def test_approval_creates_account_and_emails_credentials(self):
        self._approve()
        user = User.objects.get(email="ada@example.com")
        self.assertFalse(user.is_staff)
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body
        self.assertIn(user.username, body)
        self.assertIn("/portal/login/", body)

        # Extract password from email and log in
        password = [l for l in body.splitlines() if l.startswith("- Password:")][0].split(": ", 1)[1]
        self.assertTrue(self.client.login(username=user.username, password=password))

        resp = self.client.get("/applications/portal/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Python Weekend - Lagos")
        self.assertContains(resp, "Approved")

    def test_no_account_before_approval_or_on_rejection(self):
        self.app.status = "rejected"
        self.app.save()
        time.sleep(0.5)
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

    def test_login_page_and_logout(self):
        self.assertEqual(self.client.get("/portal/login/", follow=True).status_code, 200)
        User.objects.create_user("bob", "bob@example.com", "pw12345678!")
        self.client.login(username="bob", password="pw12345678!")
        resp = self.client.post("/applications/portal/logout/")
        self.assertEqual(resp.status_code, 302)
