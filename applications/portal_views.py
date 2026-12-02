from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.views import LoginView
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode

from core.security import check_rate_limit
from tutorials.models import Tutorial

from .models import Answer
from .participants import (
    get_or_create_participant_profile,
    get_participant_applications,
    send_participant_password_reset_email,
)
from .portal_forms import (
    PortalAuthenticationForm,
    PortalPasswordChangeForm,
    PortalPasswordResetRequestForm,
    PortalProfileForm,
    PortalSetPasswordForm,
)

User = get_user_model()


class PortalLoginView(LoginView):
    template_name = "portal/login.html"
    authentication_form = PortalAuthenticationForm
    redirect_authenticated_user = True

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

    def get_success_url(self):
        return self.get_redirect_url() or "/portal/"


@login_required(login_url="/portal/login/")
def dashboard(request):
    profile = get_or_create_participant_profile(request.user, default_must_change=False)
    applications = get_participant_applications(request.user)
    now = timezone.now()

    items = []
    upcoming_count = 0
    for app in applications:
        ev = app.event
        is_passed = bool(ev and ((ev.end_date and ev.end_date < now) or (not ev.end_date and ev.start_date and ev.start_date < now)))
        if ev and not is_passed and app.status == "approved":
            upcoming_count += 1
        items.append({
            "app": app,
            "event": ev,
            "is_passed": is_passed,
            "pass_code": f"PW-{ev.id if ev else 0}-{app.id:04d}",
        })

    approved_count = sum(1 for i in items if i["app"].status == "approved")
    pending_count = sum(1 for i in items if i["app"].status == "pending")
    rejected_count = sum(1 for i in items if i["app"].status == "rejected")

    return render(request, "portal/dashboard.html", {
        "active_nav": "dashboard",
        "profile": profile,
        "items": items,
        "total_count": len(items),
        "approved_count": approved_count,
        "pending_count": pending_count,
        "rejected_count": rejected_count,
        "upcoming_count": upcoming_count,
    })


@login_required(login_url="/portal/login/")
def application_detail(request, pk):
    profile = get_or_create_participant_profile(request.user, default_must_change=False)
    app = get_participant_applications(request.user).filter(pk=pk).first()
    if app is None:
        raise Http404("Application not found.")

    ev = app.event
    now = timezone.now()
    is_passed = bool(ev and ((ev.end_date and ev.end_date < now) or (not ev.end_date and ev.start_date and ev.start_date < now)))

    answers = list(app.answers.select_related("question").all())
    if not answers and app.form:
        answers = list(
            Answer.objects.filter(
                question__form=app.form,
                applicant_email__iexact=app.email,
            ).select_related("question")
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
        "active_nav": "dashboard",
        "profile": profile,
        "app": app,
        "event": ev,
        "is_passed": is_passed,
        "answers": answers,
        "schedule_days": schedule_days,
        "pass_code": f"PW-{ev.id if ev else 0}-{app.id:04d}",
    })


@login_required(login_url="/portal/login/")
def resources(request):
    profile = get_or_create_participant_profile(request.user, default_must_change=False)
    workshop_tutorials = Tutorial.objects.filter(
        published=True,
        resource_type="workshop_tutorial",
    ).order_by("id")
    extensions = Tutorial.objects.filter(
        published=True,
        resource_type="extension",
    ).order_by("id")
    other_tutorials = Tutorial.objects.filter(published=True).exclude(
        resource_type__in=["workshop_tutorial", "extension"]
    ).order_by("-created_at")[:6]

    return render(request, "portal/resources.html", {
        "active_nav": "resources",
        "profile": profile,
        "workshop_tutorials": workshop_tutorials,
        "extensions": extensions,
        "other_tutorials": other_tutorials,
    })


@login_required(login_url="/portal/login/")
def settings_view(request):
    profile = get_or_create_participant_profile(request.user, default_must_change=False)

    profile_form = PortalProfileForm(initial={
        "first_name": request.user.first_name,
        "last_name": request.user.last_name,
        "bio": profile.bio,
    })
    password_form = PortalPasswordChangeForm(request.user)

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "update_profile":
            profile_form = PortalProfileForm(request.POST)
            if profile_form.is_valid():
                request.user.first_name = profile_form.cleaned_data["first_name"].strip()
                request.user.last_name = profile_form.cleaned_data["last_name"].strip()
                request.user.save(update_fields=["first_name", "last_name"])
                profile.bio = profile_form.cleaned_data["bio"].strip()
                profile.save(update_fields=["bio", "updated_at"])
                messages.success(request, "Your profile details have been updated.")
                return redirect("/portal/settings/")
        elif action == "change_password":
            password_form = PortalPasswordChangeForm(request.user, request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                if profile.must_change_password:
                    profile.must_change_password = False
                    profile.save(update_fields=["must_change_password", "updated_at"])
                messages.success(request, "Your password has been updated successfully.")
                return redirect("/portal/settings/")

    return render(request, "portal/settings.html", {
        "active_nav": "settings",
        "profile": profile,
        "profile_form": profile_form,
        "password_form": password_form,
    })


@login_required(login_url="/portal/login/")
def change_password(request):
    profile = get_or_create_participant_profile(request.user, default_must_change=False)
    form = PortalPasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        if profile.must_change_password:
            profile.must_change_password = False
            profile.save(update_fields=["must_change_password", "updated_at"])
        messages.success(request, "Your password has been updated.")
        return redirect("/portal/")
    return render(request, "portal/password_change.html", {
        "active_nav": "settings",
        "profile": profile,
        "form": form,
    })


def password_reset_request(request):
    if request.user.is_authenticated:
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

            if user and user.email:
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
        profile = get_or_create_participant_profile(saved_user, default_must_change=False)
        if profile.must_change_password:
            profile.must_change_password = False
            profile.save(update_fields=["must_change_password", "updated_at"])
        messages.success(request, "Your password has been reset. You can now log in with your new password.")
        return redirect("/portal/login/")

    return render(request, "portal/password_reset_confirm.html", {
        "validlink": validlink,
        "form": form,
    })
