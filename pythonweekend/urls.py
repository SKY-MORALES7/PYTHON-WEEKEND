from django.contrib import admin
from django.contrib.auth.views import LogoutView
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import RedirectView
from applications import portal_views
from content.views import EventShortUrlRedirectView

urlpatterns = [
    path("admin/", admin.site.urls),

    # Core pages: home, about, contact, and all new static pages
    path("", include("core.urls", namespace="core")),

    # Content: blog, events (under /content/ prefix — canonical)
    path("content/", include("content.urls", namespace="content")),

    # Tutorials
    path("resources/", include("tutorials.urls", namespace="tutorials")),

    # Root-level event & organizer aliases (clean URLs for nav and footer)
    path("events/", RedirectView.as_view(url="/content/events/", permanent=False), name="events_root"),
    path("events/map/", RedirectView.as_view(url="/content/events/map/", permanent=False), name="events_map_root"),
    path("events/ical/", RedirectView.as_view(url="/content/events/ical/", permanent=False), name="events_ical_root"),
    path("blog/", RedirectView.as_view(url="/content/blog/", permanent=False), name="blog_root"),
    path("coc/", RedirectView.as_view(url="/code-of-conduct/", permanent=False), name="coc_root"),
    path("apply/organise/", RedirectView.as_view(url="/applications/organize/", permanent=False)),
    path("apply/organize/", RedirectView.as_view(url="/applications/organize/", permanent=False)),
    path("organise/", RedirectView.as_view(url="/applications/organize/", permanent=False)),
    path("organize/", RedirectView.as_view(url="/applications/organize/", permanent=False)),
    # Participant Portal (clean root-level URLs, completely separate from /admin/)
    path("portal/", portal_views.dashboard, name="portal_root"),
    path("portal/pass/", portal_views.attendee_pass_redirect, name="portal_pass_root"),
    path("portal/login/", portal_views.PortalLoginView.as_view(), name="portal_login_root"),
    path("portal/logout/", LogoutView.as_view(next_page="/portal/login/"), name="portal_logout_root"),
    path("portal/applications/<int:pk>/", portal_views.application_detail, name="portal_application_detail_root"),
    path("portal/applications/<int:pk>/ical/", portal_views.application_ical, name="portal_application_ical_root"),
    path("portal/resources/", portal_views.resources, name="portal_resources_root"),
    path("portal/resources/<slug:slug>/", portal_views.resource_detail, name="portal_resource_detail_root"),
    path("portal/notifications/", portal_views.notifications_view, name="portal_notifications_root"),
    path("portal/settings/", portal_views.settings_view, name="portal_settings_root"),
    path("portal/password/", portal_views.change_password, name="portal_password_root"),
    path("portal/password-reset/", portal_views.password_reset_request, name="portal_password_reset_root"),
    path(
        "portal/password-reset/<uidb64>/<token>/",
        portal_views.password_reset_confirm,
        name="portal_password_reset_confirm_root",
    ),


    # Community
    path("coaches/", include("coach.urls", namespace="coach")),
    path("sponsors/", include("sponsors.urls", namespace="sponsors")),
    path("applications/", include("applications.urls", namespace="applications")),

    # Flatpages (Terms, Privacy)
    path("pages/", include("django.contrib.flatpages.urls")),
]

from django.urls import re_path
from django.views.static import serve

# Serve media files (useful for local testing and simple deployments without S3)
urlpatterns += [
    re_path(r'^media/(?P<path>.*)$', serve, {
        'document_root': settings.MEDIA_ROOT,
    }),
    # Short root-level event shortcuts (e.g. /abuja/ -> /content/events/<slug>/)
    # Must remain last so all built-in routes always take priority.
    path("<slug:event_key>/", EventShortUrlRedirectView.as_view(), name="event_short_redirect"),
]

# Custom error handlers
handler404 = "core.views.handler404"
handler500 = "core.views.handler500"

# Customize Admin Site
admin.site.site_header = "Python Weekend Administration"
admin.site.site_title = "Python Weekend Admin"
admin.site.index_title = "Welcome to the Python Weekend Dashboard"

# Custom Admin App Order (Superadmins see auth first; Organizers start at content)
ADMIN_APP_ORDER = [
    "auth",
    "content",
    "coach",
    "sponsors",
    "partners",
    "applications",
    "tutorials",
    "newsletter",
    "core",
    "flatpages",
    "sites",
]
_ADMIN_APP_RANK = {label: idx for idx, label in enumerate(ADMIN_APP_ORDER)}

if not getattr(admin.site, "_pw_ordered_app_list", False):
    _orig_get_app_list = admin.site.get_app_list

    def _ordered_get_app_list(request, app_label=None):
        app_list = _orig_get_app_list(request, app_label=app_label)
        app_list.sort(
            key=lambda app: (
                _ADMIN_APP_RANK.get(app.get("app_label"), len(ADMIN_APP_ORDER)),
                (app.get("name") or "").lower(),
            )
        )
        return app_list

    admin.site.get_app_list = _ordered_get_app_list
    admin.site._pw_ordered_app_list = True
