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
        import time
        from django.core.cache import cache
        from django.core.signing import dumps
        from core.security import FORM_TIMESTAMP_SALT, compute_js_proof

        cache.clear()
        self.sub.is_active = False
        self.sub.save()

        aged_ts = dumps(time.time() - 5.0, salt=FORM_TIMESTAMP_SALT)
        with patch("core.views.send_newsletter_welcome") as mock_welcome:
            response = self.client.post(
                "/newsletter/",
                {
                    "email": "reader@example.com",
                    "website": "",
                    "company_url": "",
                    "form_ts": aged_ts,
                    "js_token": compute_js_proof(aged_ts),
                },
            )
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

    def test_header_order_partners_badge_removed_and_dispatch_archive_threshold(self):
        from content.models import BlogPost, WebsiteMenuItem

        # Header menu seeded order: Events (#1), Volunteer (#2), Resources (#3), Support Us (#4)
        resp0 = self.client.get("/")
        self.assertEqual(resp0.status_code, 200)
        html0 = resp0.content.decode("utf-8")

        # Empowered by Our Partners removed
        self.assertNotIn("Empowered by Our Partners", html0)

        # Dispatch archives hidden when < 4 published blog posts
        self.assertNotIn("See the Python Weekend Dispatch archives", html0)

        # Check Home appears right before Events, Volunteer, Resources, and Support Us in navbar
        nav_end = html0.index("</nav>")
        nav_html = html0[:nav_end]
        self.assertTrue(
            nav_html.index("Home")
            < nav_html.index("Events")
            < nav_html.index("Volunteer")
            < nav_html.index("Resources")
            < nav_html.index("Support Us")
        )
        # Mobile submenu panels start collapsed behind clickable parent toggle buttons
        self.assertIn("data-mobile-dropdown-toggle", nav_html)
        self.assertIn('aria-expanded="false"', nav_html)
        self.assertIn('data-mobile-dropdown-panel class="hidden', nav_html)
        # Also verify DB WebsiteMenuItem orders match sequential 1..7 with Home first
        expected_orders = [
            ("Home", 1, "/"),
            ("Events", 2, "/events/"),
            ("Volunteer", 3, "#"),
            ("Resources", 4, "/resources/"),
            ("Support Us", 5, "#"),
            ("What's New?", 6, "#"),
            ("Contact Us", 7, "/contact/"),
        ]
        for label, expected_order, expected_url in expected_orders:
            item = WebsiteMenuItem.objects.get(position="header", parent__isnull=True, label=label)
            self.assertEqual(item.order, expected_order)
            self.assertEqual(item.url, expected_url)

        # Create 3 published blog posts -> still hidden
        for i in range(3):
            BlogPost.objects.create(title=f"Post {i}", slug=f"post-{i}", published=True)
        resp3 = self.client.get("/")
        self.assertNotContains(resp3, "See the Python Weekend Dispatch archives")

        # 4th published blog post -> archive link appears
        BlogPost.objects.create(title="Post 4", slug="post-4", published=True)
        resp4 = self.client.get("/")
        self.assertContains(resp4, "See the Python Weekend Dispatch archives")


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


@override_settings(ALLOWED_HOSTS=["*"], DEBUG=False)
class NewsletterAntiBotTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def _aged_payload(self, email="human@example.com", age_seconds=5.0, **overrides):
        import time
        from django.core.signing import dumps
        from core.security import FORM_TIMESTAMP_SALT, compute_js_proof

        ts = dumps(time.time() - age_seconds, salt=FORM_TIMESTAMP_SALT)
        payload = {
            "email": email,
            "website": "",
            "company_url": "",
            "form_ts": ts,
            "js_token": compute_js_proof(ts),
        }
        payload.update(overrides)
        return payload

    @patch("core.views.send_newsletter_welcome")
    def test_blocks_direct_post_missing_honeypots(self, mock_welcome):
        from subscribers.models import Subscriber

        resp = self.client.post("/subscribe/", {"email": "victim@lawfirm.com"})
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(Subscriber.objects.filter(email="victim@lawfirm.com").exists())
        mock_welcome.assert_not_called()

    @patch("core.views.send_newsletter_welcome")
    def test_blocks_filled_honeypot_fields(self, mock_welcome):
        from subscribers.models import Subscriber

        for field in ("website", "company_url"):
            payload = self._aged_payload(email=f"bot-{field}@example.com", **{field: "https://spam.biz"})
            resp = self.client.post("/subscribe/", payload)
            self.assertEqual(resp.status_code, 302)
            self.assertFalse(Subscriber.objects.filter(email=f"bot-{field}@example.com").exists())
        mock_welcome.assert_not_called()

    @patch("core.views.send_newsletter_welcome")
    def test_blocks_sub_1_second_speed_trap_but_allows_fast_paste(self, mock_welcome):
        from subscribers.models import Subscriber

        # Sub-1-second automated POST is blocked
        fast_bot = self._aged_payload(email="fastbot@example.com", age_seconds=0.3)
        resp = self.client.post("/newsletter/", fast_bot)
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(Subscriber.objects.filter(email="fastbot@example.com").exists())
        mock_welcome.assert_not_called()

        # Fast human copy-paste / autofill (~1.5s) succeeds
        fast_human = self._aged_payload(email="fasthuman@example.com", age_seconds=1.5)
        resp2 = self.client.post("/newsletter/", fast_human)
        self.assertEqual(resp2.status_code, 302)
        self.assertTrue(Subscriber.objects.filter(email="fasthuman@example.com", is_active=True).exists())
        mock_welcome.assert_called_once()

    @patch("core.views.send_newsletter_welcome")
    def test_blocks_missing_or_wrong_js_token(self, mock_welcome):
        from subscribers.models import Subscriber

        payload = self._aged_payload(email="nojs@example.com", js_token="wrongtoken")
        resp = self.client.post("/subscribe/", payload)
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(Subscriber.objects.filter(email="nojs@example.com").exists())
        mock_welcome.assert_not_called()

    @patch("core.views.send_newsletter_welcome")
    def test_allows_valid_human_subscribe_on_home_and_newsletter(self, mock_welcome):
        from subscribers.models import Subscriber

        resp1 = self.client.post("/subscribe/", self._aged_payload(email="alice@example.com"))
        self.assertEqual(resp1.status_code, 302)
        self.assertTrue(Subscriber.objects.filter(email="alice@example.com", is_active=True).exists())

        resp2 = self.client.post("/newsletter/", self._aged_payload(email="bob@example.com"))
        self.assertEqual(resp2.status_code, 302)
        self.assertTrue(Subscriber.objects.filter(email="bob@example.com", is_active=True).exists())
        self.assertEqual(mock_welcome.call_count, 2)

    @patch("core.views.send_newsletter_welcome")
    def test_unsubscribe_resubscribe_backdoor_blocked(self, mock_welcome):
        from subscribers.models import Subscriber
        from core.utils import generate_unsubscribe_token

        # 1. Untokened resubscribe for brand-new victim email MUST be rejected
        resp = self.client.post(
            "/newsletter/unsubscribe/",
            {"action": "resubscribe", "email": "victim@bank.com"},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(Subscriber.objects.filter(email="victim@bank.com").exists())
        mock_welcome.assert_not_called()

        # 2. Valid signed token for an existing inactive subscriber MUST succeed
        sub = Subscriber.objects.create(email="real@example.com", is_active=False)
        tok = generate_unsubscribe_token(sub.email)
        resp2 = self.client.post(
            "/newsletter/unsubscribe/",
            {"action": "resubscribe", "email": sub.email, "token": tok},
        )
        self.assertEqual(resp2.status_code, 302)
        sub.refresh_from_db()
        self.assertTrue(sub.is_active)
        mock_welcome.assert_called_once()

    @patch("core.views.send_newsletter_welcome")
    def test_ajax_subscribe_returns_json_without_page_reload(self, mock_welcome):
        from subscribers.models import Subscriber

        headers = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
        resp = self.client.post("/subscribe/", self._aged_payload(email="ajaxuser@example.com"), **headers)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["level"], "success")
        self.assertIn("Thanks for subscribing", data["message"])
        self.assertTrue(Subscriber.objects.filter(email="ajaxuser@example.com", is_active=True).exists())
        mock_welcome.assert_called_once()

        # Duplicate AJAX submit returns info JSON
        resp_dup = self.client.post("/subscribe/", self._aged_payload(email="ajaxuser@example.com"), **headers)
        self.assertEqual(resp_dup.status_code, 200)
        self.assertEqual(resp_dup.json()["level"], "info")

        # Bot AJAX submit without honeypots/js_token is silently dropped without saving
        resp_bot = self.client.post("/subscribe/", {"email": "ajaxbot@example.com"}, **headers)
        self.assertEqual(resp_bot.status_code, 200)
        self.assertFalse(Subscriber.objects.filter(email="ajaxbot@example.com").exists())


@override_settings(ALLOWED_HOSTS=["*"])
class WebsiteMenusAndContentLiveUpdateTests(TestCase):
    def test_deactivating_menu_item_immediately_hides_it_on_frontend(self):
        from content.models import WebsiteMenuItem

        item = WebsiteMenuItem.objects.create(
            label="Test Partners Footer Link",
            url="/partners/",
            position="footer",
            footer_column="Support Us",
            order=4,
            is_active=True,
        )
        resp1 = self.client.get("/")
        self.assertEqual(resp1.status_code, 200)
        self.assertContains(resp1, "Test Partners Footer Link")

        # Update directly in DB (simulating another Gunicorn worker saving in Admin)
        WebsiteMenuItem.objects.filter(pk=item.pk).update(is_active=False)

        resp2 = self.client.get("/")
        self.assertEqual(resp2.status_code, 200)
        self.assertNotContains(resp2, "Test Partners Footer Link")

    def test_about_page_renders_what_we_do_pagecontent_and_updates_immediately(self):
        from content.models import PageContent

        PageContent.objects.update_or_create(
            key="about_what_we_do_heading",
            defaults={"page": "about", "label": "What We Do Heading", "value": "Initial About Heading"},
        )
        PageContent.objects.update_or_create(
            key="about_what_we_do_body",
            defaults={"page": "about", "label": "What We Do Body", "value": "Initial About Body Copy"},
        )
        resp1 = self.client.get("/about/")
        self.assertEqual(resp1.status_code, 200)
        self.assertContains(resp1, "Initial About Heading")
        self.assertContains(resp1, "Initial About Body Copy")

        PageContent.objects.filter(key="about_what_we_do_heading").update(value="Updated About Heading")
        resp2 = self.client.get("/about/")
        self.assertEqual(resp2.status_code, 200)
        self.assertContains(resp2, "Updated About Heading")


@override_settings(ALLOWED_HOSTS=["*"])
class GroupedQuestionsAndAnswersAdminTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import User
        from django.utils import timezone
        from content.models import Event
        from applications.models import Form, Question, EventApplication, Answer

        self.superuser = User.objects.create_superuser(
            username="qa_super", email="qa_super@example.com", password="Password123!"
        )
        now = timezone.now()
        self.event = Event.objects.create(
            title="Python Weekend Lagos",
            slug="pw-lagos-qa",
            city="Lagos",
            country="Nigeria",
            start_date=now + timezone.timedelta(days=15),
            end_date=now + timezone.timedelta(days=17),
            published=True,
        )
        self.form = Form.objects.create(event=self.event, text_header="Apply for Lagos", is_open=True)
        self.q_custom = Question.objects.create(
            form=self.form, title="Why join Lagos?", question_type="text", is_required=True, order=3
        )
        self.app = EventApplication.objects.create(
            event=self.event, form=self.form, full_name="Ada Lovelace", email="ada@example.com", status="pending"
        )
        self.ans = Answer.objects.create(
            application=self.app, question=self.q_custom, applicant_email="ada@example.com", answer="I love Python!"
        )

    def test_questions_admin_grouped_drilldown_and_flat_views(self):
        self.client.force_login(self.superuser)

        grouped = self.client.get("/admin/applications/question/")
        self.assertEqual(grouped.status_code, 200)
        self.assertContains(grouped, "Python Weekend Lagos")
        self.assertContains(grouped, "View Questions")

        drilled = self.client.get(f"/admin/applications/question/?form__event__id__exact={self.event.id}")
        self.assertEqual(drilled.status_code, 200)
        self.assertContains(drilled, "Event Application Questions")
        self.assertContains(drilled, "Why join Lagos?")

        flat = self.client.get("/admin/applications/question/?all=1")
        self.assertEqual(flat.status_code, 200)
        self.assertContains(flat, "Why join Lagos?")

    def test_answers_admin_grouped_drilldown_and_flat_views(self):
        from applications.models import Question, Answer

        # Add a second answer for the same applicant so we verify 1 row per person at Level 2
        q_age = Question.objects.create(
            form=self.form, title="How old are you?", question_type="number", is_required=True, order=4
        )
        Answer.objects.create(
            application=self.app, question=q_age, applicant_email="ada@example.com", answer="28"
        )

        self.client.force_login(self.superuser)

        # Level 1: Events list (no Preview button, only View Answers)
        grouped = self.client.get("/admin/applications/answer/")
        self.assertEqual(grouped.status_code, 200)
        self.assertContains(grouped, "Python Weekend Lagos")
        self.assertContains(grouped, "View Answers")
        self.assertNotContains(grouped, "toggleAnsPreview")

        # Level 2: 1 row per applicant for this event (Ada Lovelace appears once with 2 answers)
        event_people = self.client.get(f"/admin/applications/answer/?question__form__event__id__exact={self.event.id}")
        self.assertEqual(event_people.status_code, 200)
        self.assertContains(event_people, "Ada Lovelace")
        self.assertEqual(event_people.content.decode("utf-8").count('class="pw-person-link"'), 1)

        # Level 3: Clicking Ada's name shows all of her answers together
        person_detail = self.client.get(
            f"/admin/applications/answer/?question__form__event__id__exact={self.event.id}&applicant_email=ada@example.com"
        )
        self.assertEqual(person_detail.status_code, 200)
        self.assertContains(person_detail, "Ada Lovelace")
        self.assertContains(person_detail, "I love Python!")
        self.assertContains(person_detail, "How old are you?")
        self.assertContains(person_detail, "28")

        # Flat view still works
        flat = self.client.get("/admin/applications/answer/?all=1")
        self.assertEqual(flat.status_code, 200)
        self.assertContains(flat, "I love Python!")


@override_settings(ALLOWED_HOSTS=["*"])
class SponsorsAndPartnersGuideTests(TestCase):
    def test_sponsors_page_shows_tiers_above_listings_in_true_rank_order(self):
        from sponsors.models import Sponsor

        Sponsor.objects.create(name="Community Backer", tier="community", active=True)
        Sponsor.objects.create(name="Silver Co", tier="silver", active=True)
        Sponsor.objects.create(name="Gold Corp", tier="gold", active=True)
        Sponsor.objects.create(name="Platinum Giant", tier="platinum", active=True)

        resp = self.client.get("/sponsors/")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")

        # Tiers guide appears ABOVE the sponsor listings
        pos_guide = html.index('id="sponsorship-tiers"')
        pos_listings = html.index('id="sponsor-listings"')
        self.assertLess(pos_guide, pos_listings)

        # True hierarchy order: Platinum -> Gold -> Silver -> Community
        listings_html = html[pos_listings:]
        self.assertTrue(
            listings_html.index("Platinum Giant")
            < listings_html.index("Gold Corp")
            < listings_html.index("Silver Co")
            < listings_html.index("Community Backer")
        )
        self.assertIn("/contact/?interest=sponsor", html)

    def test_partners_page_shows_categories_above_listings_and_links_partner_interest(self):
        from partners.models import Partner

        Partner.objects.create(name="Global Org", category="global", active=True)
        Partner.objects.create(name="Local Hub", category="event", active=True)
        Partner.objects.create(name="PyGroup", category="community_supporter", active=True)

        resp = self.client.get("/partners/")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")

        pos_guide = html.index('id="partnership-categories"')
        pos_global = html.index('id="partner-listings-global"')
        self.assertLess(pos_guide, pos_global)
        self.assertIn("Global Partner", html)
        self.assertIn("Event Partner", html)
        self.assertIn("Community Supporter", html)
        self.assertIn("/contact/?interest=partner", html)

    def test_contact_form_preselects_sponsor_and_partner_from_query_param(self):
        resp_sponsor = self.client.get("/contact/?interest=sponsor")
        self.assertEqual(resp_sponsor.status_code, 200)
        self.assertEqual(resp_sponsor.context["form"].initial.get("interest"), "sponsor")

        resp_partner = self.client.get("/contact/?interest=partner")
        self.assertEqual(resp_partner.status_code, 200)
        self.assertEqual(resp_partner.context["form"].initial.get("interest"), "partner")
        self.assertContains(resp_partner, "Become a Partner")


@override_settings(ALLOWED_HOSTS=["*"])
class HomeHeroImageAdminTests(TestCase):
    def test_home_hero_image_fallback_upload_and_admin_form(self):
        import io
        from PIL import Image
        from django.contrib.auth.models import User
        from django.core.files.uploadedfile import SimpleUploadedFile
        from content.models import PageContent

        # Seeded by migration 0030
        hero_row = PageContent.objects.get(key="home_hero_image")
        self.assertEqual(hero_row.content_type, "image")

        # Default static hero renders when no custom image is uploaded
        resp_default = self.client.get("/")
        self.assertEqual(resp_default.status_code, 200)
        self.assertContains(resp_default, "code-campus-hero.jpg")

        # Admin edit view renders image upload field (and not text value box)
        su = User.objects.create_superuser("hero_su", "hero_su@example.com", "Password123!")
        self.client.force_login(su)
        admin_resp = self.client.get(f"/admin/content/pagecontent/{hero_row.pk}/change/")
        self.assertEqual(admin_resp.status_code, 200)
        self.assertContains(admin_resp, 'name="image"')
        self.assertNotContains(admin_resp, 'name="value"')

        # Uploading a custom hero image immediately renders on Home page
        buf = io.BytesIO()
        Image.new("RGB", (80, 40), color=(22, 33, 62)).save(buf, format="PNG")
        hero_row.image = SimpleUploadedFile("custom_hero_banner.png", buf.getvalue(), content_type="image/png")
        hero_row.save()
        try:
            resp_custom = self.client.get("/")
            self.assertEqual(resp_custom.status_code, 200)
            self.assertContains(resp_custom, hero_row.image.url)
        finally:
            if hero_row.image:
                hero_row.image.delete(save=False)


@override_settings(ALLOWED_HOSTS=["*"])
class AdminImagePreviewTests(TestCase):
    def test_preview_widget_renders_on_all_image_admins_and_lists(self):
        import io
        from PIL import Image
        from django.contrib.auth.models import User
        from django.core.files.uploadedfile import SimpleUploadedFile
        from sponsors.models import Sponsor
        from partners.models import Partner
        from coach.models import Coach

        su = User.objects.create_superuser("img_su", "img_su@example.com", "Password123!")
        self.client.force_login(su)

        def _make_img(name):
            buf = io.BytesIO()
            Image.new("RGB", (40, 40), color=(48, 105, 152)).save(buf, format="PNG")
            return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")

        sp = Sponsor.objects.create(name="Preview Sponsor", tier="gold", logo=_make_img("sp_prev.png"))
        pt = Partner.objects.create(name="Preview Partner", category="global", logo=_make_img("pt_prev.png"))
        co = Coach.objects.create(name="Preview Coach", role="Mentor", photo=_make_img("co_prev.png"))

        try:
            from content.models import PageContent
            hero_row = PageContent.objects.get(key="home_hero_image")
            for url, expected_img in [
                (f"/admin/sponsors/sponsor/{sp.pk}/change/", sp.logo.url),
                (f"/admin/partners/partner/{pt.pk}/change/", pt.logo.url),
                (f"/admin/coach/coach/{co.pk}/change/", co.photo.url),
                (f"/admin/content/pagecontent/{hero_row.pk}/change/", None),
                ("/admin/content/event/add/", None),
                ("/admin/content/blogpost/add/", None),
                ("/admin/applications/form/add/", None),
                ("/admin/tutorials/tutorial/add/", None),
            ]:
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200, f"Failed on {url}")
                self.assertContains(resp, "pw-img-preview-wrap")
                self.assertContains(resp, "admin_image_preview.js")
                self.assertContains(resp, "Max file size: 8 MB.")
                if expected_img:
                    self.assertContains(resp, expected_img)

            for list_url, expected_img in [
                ("/admin/sponsors/sponsor/", sp.logo.url),
                ("/admin/partners/partner/", pt.logo.url),
                ("/admin/coach/coach/", co.photo.url),
            ]:
                lresp = self.client.get(list_url)
                self.assertEqual(lresp.status_code, 200, f"Failed on {list_url}")
                self.assertContains(lresp, expected_img)

            # Oversized (> 8 MB) upload must be rejected cleanly by Django form validation
            buf = io.BytesIO()
            Image.new("RGB", (20, 20), color=(255, 0, 0)).save(buf, format="PNG")
            oversized_bytes = buf.getvalue() + (b"\x00" * (9 * 1024 * 1024))
            oversized = SimpleUploadedFile("huge.png", oversized_bytes, content_type="image/png")
            post_resp = self.client.post(
                "/admin/sponsors/sponsor/add/",
                {"name": "Huge Logo Sponsor", "tier": "gold", "active": "on", "logo": oversized},
            )
            self.assertEqual(post_resp.status_code, 200)
            self.assertContains(post_resp, "Maximum allowed size is 8 MB.")
            self.assertFalse(Sponsor.objects.filter(name="Huge Logo Sponsor").exists())
        finally:
            for f in (sp.logo, pt.logo, co.photo):
                if f:
                    f.delete(save=False)








