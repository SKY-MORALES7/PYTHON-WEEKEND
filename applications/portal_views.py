from functools import wraps
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.views import LoginView
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode

from core.security import check_rate_limit
from tutorials.models import Tutorial

from .models import ParticipantProfile, PortalNotificationRead
from .participants import (
    get_participant_applications,
    get_participant_notifications,
    is_approved_participant,
    send_participant_password_reset_email,
)
from .portal_forms import (
    PortalAuthenticationForm,
    PortalAvatarForm,
    PortalPasswordChangeForm,
    PortalPasswordResetRequestForm,
    PortalProfileForm,
    PortalSetPasswordForm,
)

User = get_user_model()


def approved_participant_required(view_func):
    """Allow access ONLY to authenticated users with an approved EventApplication."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            next_qs = urlencode({"next": request.get_full_path()})
            return redirect(f"/portal/login/?{next_qs}")
        if not is_approved_participant(request.user):
            messages.error(
                request,
                "Only approved workshop participants can access the Participant Portal.",
            )
            return redirect("/portal/login/")
        return view_func(request, *args, **kwargs)
    return _wrapped


class PortalLoginView(LoginView):
    template_name = "portal/login.html"
    authentication_form = PortalAuthenticationForm
    redirect_authenticated_user = False

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and is_approved_participant(request.user):
            return redirect(self.get_success_url())
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        is_allowed, _ = check_rate_limit(
            request,
            "portal_login",
            max_requests=10,
            window_seconds=600,
        )
        if not is_allowed:
            messages.error(
                request,
                "Too many login attempts. Please wait a few minutes before trying again.",
            )
            return redirect("/portal/login/")
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.get_user()
        is_first_login = user.last_login is None
        response = super().form_valid(form)
        if is_first_login:
            self.request.session["portal_first_visit_ts"] = timezone.now().timestamp()
        else:
            self.request.session.pop("portal_first_visit_ts", None)
        return response

    def get_success_url(self):
        return self.get_redirect_url() or "/portal/"


@approved_participant_required
def dashboard(request):
    first_visit_ts = request.session.get("portal_first_visit_ts")
    is_first_visit = False
    if request.user.last_login is None:
        is_first_visit = True
    elif first_visit_ts is not None:
        try:
            is_first_visit = (timezone.now().timestamp() - float(first_visit_ts)) < 7200
        except (TypeError, ValueError):
            is_first_visit = False

    applications = get_participant_applications(request.user)
    now = timezone.now()

    items = []
    upcoming_count = 0
    for app in applications:
        ev = app.event
        is_passed = bool(
            ev and (
                (ev.end_date and ev.end_date < now)
                or (not ev.end_date and ev.start_date and ev.start_date < now)
            )
        )
        if ev and not is_passed and app.status == "approved":
            upcoming_count += 1
        items.append({
            "app": app,
            "event": ev,
            "is_passed": is_passed,
        })

    approved_count = sum(1 for i in items if i["app"].status == "approved")
    pending_count = sum(1 for i in items if i["app"].status == "pending")
    rejected_count = sum(1 for i in items if i["app"].status == "rejected")

    return render(request, "portal/dashboard.html", {
        "active_nav": "dashboard",
        "is_first_visit": is_first_visit,
        "items": items,
        "total_count": len(items),
        "approved_count": approved_count,
        "pending_count": pending_count,
        "rejected_count": rejected_count,
        "upcoming_count": upcoming_count,
    })


@approved_participant_required
def attendee_pass_redirect(request):
    """Redirect to the participant's upcoming approved event pass (or most recent approved pass)."""
    applications = list(get_participant_applications(request.user))
    if not applications:
        return redirect("/portal/")

    now = timezone.now()
    target = None
    for app in applications:
        ev = app.event
        is_passed = bool(
            ev and (
                (ev.end_date and ev.end_date < now)
                or (not ev.end_date and ev.start_date and ev.start_date < now)
            )
        )
        if not is_passed:
            target = app
            break

    if target is None:
        target = applications[0]

    return redirect(f"/portal/applications/{target.pk}/")


def _ical_escape(text):
    return (
        str(text or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _format_event_location(ev):
    if not ev:
        return ""
    if getattr(ev, "is_online", False):
        return (ev.meeting_url or "").strip() or "Online Workshop (join link in Participant Portal)"
    parts = [p.strip() for p in [ev.venue_name, ev.location, ev.city, ev.country] if p and p.strip()]
    seen = []
    for p in parts:
        if p not in seen:
            seen.append(p)
    return ", ".join(seen)


def _fold_ical_line(line):
    """Fold an iCalendar content line at <= 75 UTF-8 octets per RFC 5545 Section 3.1."""
    if len(line.encode("utf-8")) <= 75:
        return line
    parts = []
    current = ""
    current_bytes = 0
    for ch in line:
        ch_bytes = len(ch.encode("utf-8"))
        if current_bytes + ch_bytes > 75:
            parts.append(current)
            current = " " + ch
            current_bytes = 1 + ch_bytes
        else:
            current += ch
            current_bytes += ch_bytes
    if current:
        parts.append(current)
    return "\r\n".join(parts)


def _google_calendar_url(ev):
    if not ev or not ev.start_date:
        return ""
    from datetime import timedelta, timezone as dt_timezone
    start_utc = ev.start_date.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    end_dt = ev.end_date if (ev.end_date and ev.end_date > ev.start_date) else (ev.start_date + timedelta(hours=2))
    end_utc = end_dt.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    params = urlencode({
        "action": "TEMPLATE",
        "text": ev.title or "Python Weekend Workshop",
        "dates": f"{start_utc}/{end_utc}",
        "location": _format_event_location(ev),
        "details": (ev.description[:400] if ev.description else "Python Weekend Workshop — confirmed attendee pass."),
    })
    return f"https://calendar.google.com/calendar/render?{params}"


@approved_participant_required
def application_ical(request, pk):
    """Serve an RFC 5545 .ics calendar entry inline so mobile/iOS browsers open the native Calendar sheet."""
    from datetime import timedelta, timezone as dt_timezone

    app = get_participant_applications(request.user).filter(pk=pk).first()
    if app is None or not app.event or not app.event.start_date:
        raise Http404("Event calendar entry not found.")

    ev = app.event
    end_dt = ev.end_date if (ev.end_date and ev.end_date > ev.start_date) else (ev.start_date + timedelta(hours=2))
    dtstart = ev.start_date.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dtend = end_dt.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dtstamp = timezone.now().astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    location = _format_event_location(ev)
    description = ev.description[:400] if ev.description else f"Python Weekend workshop — {ev.title}."
    portal_url = request.build_absolute_uri(f"/portal/applications/{app.pk}/")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Python Weekend//Participant Portal//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:pw-event-{ev.pk}-app-{app.pk}@pythonweekend.org",
        f"DTSTAMP:{dtstamp}",
        f"DTSTART:{dtstart}",
        f"DTEND:{dtend}",
        f"SUMMARY:{_ical_escape(ev.title)}",
        f"LOCATION:{_ical_escape(location)}",
        f"DESCRIPTION:{_ical_escape(description)}",
        f"URL:{portal_url}",
        "BEGIN:VALARM",
        "TRIGGER:-P1D",
        "ACTION:DISPLAY",
        f"DESCRIPTION:Reminder: {_ical_escape(ev.title)} starts tomorrow!",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    ics_body = "\r\n".join(_fold_ical_line(line) for line in lines) + "\r\n"
    filename = f"{ev.slug or f'python-weekend-{ev.pk}'}.ics"
    response = HttpResponse(ics_body, content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = f'inline; filename="{filename}"'
    return response


@approved_participant_required
def application_detail(request, pk):
    app = get_participant_applications(request.user).filter(pk=pk).first()
    if app is None:
        raise Http404("Application not found.")

    ev = app.event
    now = timezone.now()
    is_passed = bool(
        ev and (
            (ev.end_date and ev.end_date < now)
            or (not ev.end_date and ev.start_date and ev.start_date < now)
        )
    )

    schedule_days = []
    if ev:
        if ev.day1_schedule_lines():
            schedule_days.append({
                "label": "Day 1",
                "title": ev.day1_title or "Workshop Day 1",
                "lines": ev.day1_schedule_lines(),
            })
        if ev.day2_schedule_lines():
            schedule_days.append({
                "label": "Day 2",
                "title": ev.day2_title or "Workshop Day 2",
                "lines": ev.day2_schedule_lines(),
            })
        if ev.day3_schedule_lines():
            schedule_days.append({
                "label": "Day 3",
                "title": ev.day3_title or "Workshop Day 3",
                "lines": ev.day3_schedule_lines(),
            })

    return render(request, "portal/application_detail.html", {
        "active_nav": "pass",
        "app": app,
        "event": ev,
        "is_passed": is_passed,
        "schedule_days": schedule_days,
        "google_calendar_url": _google_calendar_url(ev),
    })


@approved_participant_required
def resources(request):
    try:
        workshop_tutorials = Tutorial.objects.filter(
            published=True,
            resource_type="workshop_tutorial",
        ).order_by("id")
        extensions = Tutorial.objects.filter(
            published=True,
            resource_type="extension",
        ).order_by("id")
    except Exception:
        workshop_tutorials = Tutorial.objects.none()
        extensions = Tutorial.objects.none()

    return render(request, "portal/resources.html", {
        "active_nav": "resources",
        "workshop_tutorials": workshop_tutorials,
        "extensions": extensions,
    })


@approved_participant_required
def resource_detail(request, slug):
    """Render a published tutorial chapter or extension inside the Participant Portal workspace."""
    tutorial = (
        Tutorial.objects.filter(published=True, slug=slug)
        .prefetch_related("sections")
        .first()
    )
    if tutorial is None:
        raise Http404("Tutorial not found.")

    sections = list(tutorial.sections.all())
    siblings = list(
        Tutorial.objects.filter(
            published=True,
            resource_type=tutorial.resource_type,
        ).order_by("id")
    )
    prev_tutorial = None
    next_tutorial = None
    for idx, item in enumerate(siblings):
        if item.pk == tutorial.pk:
            if idx > 0:
                prev_tutorial = siblings[idx - 1]
            if idx + 1 < len(siblings):
                next_tutorial = siblings[idx + 1]
            break

    return render(request, "portal/resource_detail.html", {
        "active_nav": "resources",
        "tutorial": tutorial,
        "sections": sections,
        "prev_tutorial": prev_tutorial,
        "next_tutorial": next_tutorial,
    })


@approved_participant_required
def notifications_view(request):
    """Show notifications targeted to this participant and automatically mark unread ones as read."""
    notifications = list(get_participant_notifications(request.user))
    notif_ids = [n.pk for n in notifications]
    already_read_ids = set(
        PortalNotificationRead.objects.filter(
            user=request.user,
            notification_id__in=notif_ids,
        ).values_list("notification_id", flat=True)
    )

    items = []
    to_mark_read = []
    for notif in notifications:
        is_new = notif.pk not in already_read_ids
        items.append({
            "notification": notif,
            "is_new": is_new,
        })
        if is_new:
            to_mark_read.append(
                PortalNotificationRead(notification=notif, user=request.user)
            )

    if to_mark_read:
        PortalNotificationRead.objects.bulk_create(to_mark_read, ignore_conflicts=True)

    return render(request, "portal/notifications.html", {
        "active_nav": "notifications",
        "items": items,
        "new_count": len(to_mark_read),
    })


@approved_participant_required
def settings_view(request):
    avatar_form = PortalAvatarForm()
    profile_form = PortalProfileForm(
        request.user,
        initial={"username": request.user.username},
    )
    password_form = PortalPasswordChangeForm(request.user)

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "update_avatar":
            avatar_form = PortalAvatarForm(request.POST, request.FILES)
            if avatar_form.is_valid():
                profile, _ = ParticipantProfile.objects.get_or_create(user=request.user)
                profile.avatar = avatar_form.cleaned_data["avatar"]
                profile.save(update_fields=["avatar", "updated_at"])
                messages.success(request, "Your profile photo has been updated.")
                return redirect("/portal/settings/")
        elif action == "remove_avatar":
            profile = ParticipantProfile.objects.filter(user=request.user).first()
            if profile and profile.avatar:
                profile.avatar.delete(save=False)
                profile.avatar = None
                profile.save(update_fields=["avatar", "updated_at"])
                messages.success(request, "Your profile photo has been removed.")
            return redirect("/portal/settings/")
        elif action == "update_profile":
            profile_form = PortalProfileForm(request.user, request.POST)
            if profile_form.is_valid():
                new_username = profile_form.cleaned_data["username"]
                if new_username != request.user.username:
                    request.user.username = new_username
                    request.user.save(update_fields=["username"])
                    messages.success(request, "Your username has been updated.")
                else:
                    messages.info(request, "Your username is unchanged.")
                return redirect("/portal/settings/")
        elif action == "change_password":
            password_form = PortalPasswordChangeForm(request.user, request.POST)
            if password_form.is_valid():
                user = password_form.save()
                ParticipantProfile.objects.filter(user=user, must_change_password=True).update(
                    must_change_password=False
                )
                update_session_auth_hash(request, user)
                messages.success(request, "Your password has been updated successfully.")
                return redirect("/portal/settings/")

    return render(request, "portal/settings.html", {
        "active_nav": "settings",
        "avatar_form": avatar_form,
        "profile_form": profile_form,
        "password_form": password_form,
    })


@approved_participant_required
def change_password(request):
    form = PortalPasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        ParticipantProfile.objects.filter(user=user, must_change_password=True).update(
            must_change_password=False
        )
        update_session_auth_hash(request, user)
        messages.success(request, "Your password has been updated.")
        return redirect("/portal/")
    return render(request, "portal/password_change.html", {
        "active_nav": "settings",
        "form": form,
    })


def password_reset_request(request):
    if request.user.is_authenticated and is_approved_participant(request.user):
        return redirect("/portal/settings/")

    form = PortalPasswordResetRequestForm(request.POST or None)
    sent = False

    if request.method == "POST":
        is_allowed, _ = check_rate_limit(
            request,
            "portal_password_reset",
            max_requests=5,
            window_seconds=600,
        )
        if not is_allowed:
            messages.error(request, "Too many reset requests. Please wait a few minutes and try again.")
            return redirect("/portal/password-reset/")

        if form.is_valid():
            identifier = form.cleaned_data["identifier"].strip()
            if "@" in identifier:
                user = User.objects.filter(email__iexact=identifier, is_active=True).first()
            else:
                user = User.objects.filter(username__iexact=identifier, is_active=True).first()

            if user and user.email and is_approved_participant(user):
                send_participant_password_reset_email(user, request=request)
            sent = True

    return render(request, "portal/password_reset.html", {
        "form": form,
        "sent": sent,
    })


def password_reset_confirm(request, uidb64, token):
    user = None
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid, is_active=True)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    validlink = bool(user is not None and default_token_generator.check_token(user, token))
    form = PortalSetPasswordForm(user, request.POST or None) if validlink else None

    if validlink and request.method == "POST" and form.is_valid():
        saved_user = form.save()
        ParticipantProfile.objects.filter(user=saved_user, must_change_password=True).update(
            must_change_password=False
        )
        messages.success(request, "Your password has been reset. You can now log in with your new password.")
        return redirect("/portal/login/")

    return render(request, "portal/password_reset_confirm.html", {
        "validlink": validlink,
        "form": form,
    })
