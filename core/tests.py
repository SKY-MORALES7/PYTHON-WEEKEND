from unittest.mock import patch

from django.test import TestCase, override_settings

from core.utils import send_newsletter_welcome


class NewsletterEmailTests(TestCase):
    @override_settings(EMAIL_ENABLED=True, EMAIL_HOST_PASSWORD="")
    @patch("threading.Thread")
    def test_send_newsletter_welcome_skips_when_email_not_configured(self, mock_thread):
        send_newsletter_welcome("user@example.com")
        mock_thread.assert_not_called()

    @override_settings(EMAIL_ENABLED=True, EMAIL_HOST_PASSWORD="secret")
    @patch("threading.Thread")
    def test_send_newsletter_welcome_queues_background_send(self, mock_thread):
        send_newsletter_welcome("user@example.com")
        mock_thread.assert_called_once()
        self.assertTrue(mock_thread.call_args.kwargs["daemon"])


class NewsletterUnsubscribeTests(TestCase):
    def setUp(self):
        from subscribers.models import Subscriber
        self.sub = Subscriber.objects.create(email="reader@example.com", is_active=True)

    def test_unsubscribe_via_token_link(self):
        from core.utils import get_unsubscribe_url
        unsub_url = get_unsubscribe_url(self.sub.email)
        token = unsub_url.split("/unsubscribe/")[1].strip("/")

        response = self.client.get(f"/newsletter/unsubscribe/{token}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "You have been unsubscribed")

        self.sub.refresh_from_db()
        self.assertFalse(self.sub.is_active)

    def test_resubscribe_reactivates_inactive_subscriber(self):
        self.sub.is_active = False
        self.sub.save()

        with patch("core.views.send_newsletter_welcome") as mock_welcome:
            response = self.client.post("/newsletter/", {"email": "reader@example.com"})
            self.assertEqual(response.status_code, 302)
            mock_welcome.assert_called_once()

        self.sub.refresh_from_db()
        self.assertTrue(self.sub.is_active)

    def test_manual_unsubscribe_form(self):
        response = self.client.post("/newsletter/unsubscribe/", {"email": "reader@example.com"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "You have been unsubscribed")

        self.sub.refresh_from_db()
        self.assertFalse(self.sub.is_active)


class ContactNotificationTests(TestCase):
    @patch("core.utils.send_resend_email")
    def test_contact_form_delivers_acknowledgment_and_staff_alert(self, mock_send):
        from core.models import ContactMessage
        from core.utils import _deliver_contact_notifications

        _deliver_contact_notifications("Jane Doe", "jane@example.com", "coach", "I want to coach.")
        # Expect at least 2 emails sent: one to submitter, one to staff
        self.assertGreaterEqual(mock_send.call_count, 2)
        submitter_call = mock_send.call_args_list[0]
        self.assertIn("jane@example.com", submitter_call.kwargs["recipient_list"])


@override_settings(ALLOWED_HOSTS=["*"])
class HomePageRestructureTests(TestCase):
    def _create_upcoming_events(self, count):
        from django.utils import timezone
        from content.models import Event

        events = []
        for idx in range(count):
            start = timezone.now() + timezone.timedelta(days=5 + idx)
            events.append(
                Event.objects.create(
                    title=f"Python Weekend City {idx + 1}",
                    slug=f"pw-city-{idx + 1}",
                    city=f"City {idx + 1}",
                    country="Nigeria",
                    start_date=start,
                    end_date=start + timezone.timedelta(days=2),
                    published=True,
                )
            )
        return events

    def test_upcoming_events_no_header_buttons_and_load_more_threshold(self):
        # 3 upcoming events -> no Load More button, no All events / Past events header buttons
        self._create_upcoming_events(3)
        resp3 = self.client.get("/")
        self.assertEqual(resp3.status_code, 200)
        self.assertNotContains(resp3, ">All events<")
        self.assertNotContains(resp3, ">Past events<")
        self.assertNotContains(resp3, 'id="pw-load-more-events"')
        self.assertNotContains(resp3, 'data-upcoming-extra="1"')

        # Add 7 more (10 total) -> first 3 visible, 7 hidden, centered Load More shown
        from django.utils import timezone
        from content.models import Event
        for idx in range(3, 10):
            start = timezone.now() + timezone.timedelta(days=5 + idx)
            Event.objects.create(
                title=f"Python Weekend City {idx + 1}",
                slug=f"pw-city-{idx + 1}",
                city=f"City {idx + 1}",
                country="Nigeria",
                start_date=start,
                end_date=start + timezone.timedelta(days=2),
                published=True,
            )

        resp10 = self.client.get("/")
        self.assertEqual(resp10.status_code, 200)
        self.assertContains(resp10, 'id="pw-load-more-events"')
        self.assertEqual(resp10.content.decode("utf-8").count('data-upcoming-extra="1"'), 7)

    def test_home_section_order_sponsors_threshold_and_partners_separation(self):
        from sponsors.models import Sponsor
        from partners.models import Partner

        # 4 sponsors -> View All Sponsors NOT shown
        for i in range(4):
            Sponsor.objects.create(name=f"Sponsor {i + 1}", tier="gold", active=True)
        Partner.objects.create(name="Dedicated Partner Inc", category="global", active=True)

        resp4 = self.client.get("/")
        self.assertEqual(resp4.status_code, 200)
        html = resp4.content.decode("utf-8")

        # Coaches showcase removed, but coaches spotlight link remains
        self.assertNotIn("Python Weekend Coaches", html)
        self.assertNotIn("View All Coaches", html)
        self.assertIn("coaches spotlight", html)
        self.assertIn('href="/coaches/"', html)

        # View All Sponsors hidden at <= 4 sponsors
        self.assertNotIn("View All Sponsors", html)

        # Partners section shows Partner model (not Sponsor)
        self.assertIn("Dedicated Partner Inc", html)

        # Exact section ordering on page
        pos_upcoming = html.index('id="upcoming-events"')
        pos_sponsors = html.index("Python Weekend Sponsors")
        pos_support = html.index("Support our work")
        pos_newsletter = html.index("Stay up to date!")
        pos_blog = html.index("Latest from our blog")
        pos_community = html.index("Check out our community!")
        pos_partners = html.index('id="home-partners"')
        self.assertTrue(
            pos_upcoming < pos_sponsors < pos_support < pos_newsletter < pos_blog < pos_community < pos_partners
        )

        # 5th sponsor -> View All Sponsors now appears
        Sponsor.objects.create(name="Sponsor 5", tier="silver", active=True)
        resp5 = self.client.get("/")
        self.assertEqual(resp5.status_code, 200)
        self.assertContains(resp5, "View All Sponsors")


@override_settings(ALLOWED_HOSTS=["*"])
class FlatPageAdminSuperuserOnlyTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import User, Permission
        from django.contrib.contenttypes.models import ContentType
        from django.contrib.flatpages.models import FlatPage

        self.superuser = User.objects.create_superuser(
            username="superflat", email="superflat@example.com", password="Password123!"
        )
        self.organizer = User.objects.create_user(
            username="orgflat", email="orgflat@example.com", password="Password123!",
            is_staff=True, is_superuser=False,
        )
        # Even if raw model permissions exist on the staff user, admin must still block access
        ct = ContentType.objects.get_for_model(FlatPage)
        self.organizer.user_permissions.set(Permission.objects.filter(content_type=ct))

    def test_organizer_cannot_access_flatpages_admin(self):
        self.client.force_login(self.organizer)
        resp = self.client.get("/admin/flatpages/flatpage/")
        self.assertEqual(resp.status_code, 403)

        add_resp = self.client.get("/admin/flatpages/flatpage/add/")
        self.assertEqual(add_resp.status_code, 403)

    def test_superuser_can_create_flatpage_with_site_auto_attached(self):
        from django.contrib.flatpages.models import FlatPage
        from django.contrib.sites.models import Site

        self.client.force_login(self.superuser)
        add_get = self.client.get("/admin/flatpages/flatpage/add/")
        self.assertEqual(add_get.status_code, 200)
        self.assertNotContains(add_get, 'name="sites"')

        resp = self.client.post(
            "/admin/flatpages/flatpage/add/",
            {
                "url": "/community-guidelines/",
                "title": "Community Guidelines",
                "content": "Be kind and welcoming.",
                "registration_required": "",
                "template_name": "",
            },
        )
        self.assertEqual(resp.status_code, 302)
        fp = FlatPage.objects.get(url="/community-guidelines/")
        self.assertIn(Site.objects.get_current(), fp.sites.all())



