from django.urls import path
from django.contrib.auth.views import LogoutView
from .views import ApplicationFormView, OrganizeWizardView, OrganizeSuccessView
from . import portal_views

app_name = "applications"

urlpatterns = [
    path("apply/<int:form_id>/", ApplicationFormView.as_view(), name="apply"),

    # Participant portal (also mounted at /portal/ in the project urls)
    path("portal/", portal_views.dashboard, name="portal_dashboard"),
    path("portal/login/", portal_views.PortalLoginView.as_view(), name="portal_login"),
    path("portal/logout/", LogoutView.as_view(next_page="/portal/login/"), name="portal_logout"),
    path("portal/password/", portal_views.change_password, name="portal_password"),

    # Organizer application wizard
    path("organize/", OrganizeWizardView.as_view(), name="organize_start"),
    path("organize/step/<int:step>/", OrganizeWizardView.as_view(), name="organize_step"),
    path("organize/success/", OrganizeSuccessView.as_view(), name="organize_success"),
]
