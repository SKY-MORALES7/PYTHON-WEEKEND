from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.utils import timezone

from .models import EventApplication


class PortalLoginView(LoginView):
    template_name = "portal/login.html"
    redirect_authenticated_user = True

    def get_success_url(self):
        return self.get_redirect_url() or "/portal/"


@login_required(login_url="/portal/login/")
def dashboard(request):
    applications = (
        EventApplication.objects.filter(email__iexact=request.user.email)
        .select_related("event")
        .order_by("-created_at", "-id")
        if request.user.email
        else EventApplication.objects.none()
    )
    now = timezone.now()
    items = []
    for app in applications:
        ev = app.event
        is_passed = bool(ev and ev.end_date and ev.end_date < now)
        items.append({"app": app, "event": ev, "is_passed": is_passed})

    approved = [i for i in items if i["app"].status == "approved"]
    return render(request, "portal/dashboard.html", {
        "items": items,
        "approved_count": len(approved),
        "pending_count": sum(1 for i in items if i["app"].status == "pending"),
    })


@login_required(login_url="/portal/login/")
def change_password(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, "Your password has been updated.")
        return redirect("applications:portal_dashboard")
    return render(request, "portal/password_change.html", {"form": form})
