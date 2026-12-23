from django.urls import path
from django.contrib.auth.views import LogoutView
from .views import (
    ApplicationFormView,
    ApplicationFormPreviewView,
    OrganizeWizardView,
    OrganizeSuccessView,
)
from . import portal_views

app_name = "applications"

urlpatterns = [
    path("apply/<int:form_id>/", ApplicationFormView.as_view(), name="apply"),
    path("apply/<int:form_id>/preview/", ApplicationFormPreviewView.as_view(), name="apply_preview"),

    # Participant portal (also mounted directly at /portal/ in project urls)
    path("portal/", portal_views.dashboard, name="portal_dashboard"),
    path("portal/pass/", portal_views.attendee_pass_redirect, name="portal_pass"),
    path("portal/login/", portal_views.PortalLoginView.as_view(), name="portal_login"),
    path("portal/logout/", LogoutView.as_view(next_page="/portal/login/"), name="portal_logout"),
    path("portal/applications/<int:pk>/", portal_views.application_detail, name="portal_application_detail"),
    path("portal/applications/<int:pk>/ical/", portal_views.application_ical, name="portal_application_ical"),
    path("portal/resources/", portal_views.resources, name="portal_resources"),
    path("portal/resources/<slug:slug>/", portal_views.resource_detail, name="portal_resource_detail"),
    path("portal/notifications/", portal_views.notifications_view, name="portal_notifications"),
    path("portal/settings/", portal_views.settings_view, name="portal_settings"),
    path("portal/password/", portal_views.change_password, name="portal_password"),
    path("portal/password-reset/", portal_views.password_reset_request, name="portal_password_reset"),
    path(
        "portal/password-reset/<uidb64>/<token>/",
        portal_views.password_reset_confirm,
        name="portal_password_reset_confirm",
    ),

    # Organizer application wizard
    path("organize/", OrganizeWizardView.as_view(), name="organize_start"),
    path("organize/step/<int:step>/", OrganizeWizardView.as_view(), name="organize_step"),
    path("organize/success/", OrganizeSuccessView.as_view(), name="organize_success"),
]
