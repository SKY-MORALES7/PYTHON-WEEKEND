from django.contrib.auth.models import Group, Permission, User
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase, override_settings

from .models import Partner


@override_settings(ALLOWED_HOSTS=["*"])
class PartnerAppTests(TestCase):
    def test_partner_creation_and_partners_page(self):
        Partner.objects.create(name="Global Corp", category="global", active=True)
        Partner.objects.create(name="Local Hub", category="event", active=True)
        Partner.objects.create(name="PyCommunity", category="community_supporter", active=True)
        Partner.objects.create(name="Inactive Org", category="global", active=False)

        resp = self.client.get("/partners/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Global Corp")
        self.assertContains(resp, "Local Hub")
        self.assertContains(resp, "PyCommunity")
        self.assertNotContains(resp, "Inactive Org")

    def test_organizer_can_only_edit_own_partner_in_admin(self):
        org1 = User.objects.create_user("org1", "org1@example.com", "StrongPass123!", is_staff=True)
        org2 = User.objects.create_user("org2", "org2@example.com", "StrongPass123!", is_staff=True)
        group, _ = Group.objects.get_or_create(name="Organizers")
        ct = ContentType.objects.get_for_model(Partner)
        group.permissions.add(*Permission.objects.filter(content_type=ct))
        org1.groups.add(group)
        org2.groups.add(group)

        partner = Partner.objects.create(name="Org1 Partner", category="event", created_by=org1)

        self.client.login(username="org1", password="StrongPass123!")
        resp1 = self.client.post(f"/admin/partners/partner/{partner.pk}/change/", {
            "name": "Org1 Partner Updated",
            "category": "global",
            "active": "on",
            "website": "",
            "tagline": "",
        })
        self.assertEqual(resp1.status_code, 302)
        partner.refresh_from_db()
        self.assertEqual(partner.name, "Org1 Partner Updated")

        self.client.login(username="org2", password="StrongPass123!")
        resp2 = self.client.post(f"/admin/partners/partner/{partner.pk}/change/", {
            "name": "Hacked Partner",
            "category": "event",
            "active": "on",
        })
        self.assertEqual(resp2.status_code, 403)
        partner.refresh_from_db()
        self.assertEqual(partner.name, "Org1 Partner Updated")
