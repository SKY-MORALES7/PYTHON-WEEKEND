# from django.shortcuts import render, redirect, get_object_or_404
# from django.contrib import messages
# from django.views import View
# from django.utils import timezone

# from content.models import Tutorial, BlogPost, Event
# from .forms import ContactForm


# class HomeView(View):
#     template_name = "core/home.html"

#     def get(self, request):
#         context = {
#             "tutorials": Tutorial.objects.filter(published=True).order_by("-created_at")[:3],
#             "blog_posts": BlogPost.objects.filter(published=True).order_by("-published_at")[:3],
#             "upcoming_events": Event.objects.filter(published=True, start_date__gte=timezone.now()).order_by("start_date")[:3],
#             "default_highlights": [
#                 {"icon": "🐍", "title": "Python fundamentals", "description": "Variables, loops, functions — the building blocks you'll use in every project."},
#                 {"icon": "🎸", "title": "Django from scratch", "description": "Models, views, templates. Build a real web app, not just 'Hello World'."},
#                 {"icon": "🚀", "title": "Deploy it", "description": "Get your project live by the end of day two. Something you can actually share."},
#             ],
#         }
#         return render(request, self.template_name, context)


# class AboutView(View):
#     template_name = "core/about.html"

#     def get(self, request):
#         return render(request, self.template_name)


# class ContactView(View):
#     template_name = "core/contact.html"

#     def get(self, request):
#         initial = {}
#         event_slug = request.GET.get("event")
#         if event_slug:
#             try:
#                 event = Event.objects.get(slug=event_slug, published=True)
#                 initial["interest"] = "attend"
#                 initial["message"] = f"I'm interested in attending the event: {event.title}"
#             except Event.DoesNotExist:
#                 pass
#         form = ContactForm(initial=initial)
#         return render(request, self.template_name, {"form": form})

#     def post(self, request):
#         form = ContactForm(request.POST)
#         if form.is_valid():
#             form.save()
#             messages.success(request, "Thanks! We'll be in touch soon.")
#             return redirect("core:contact")
#         messages.error(request, "There were errors with your submission. Please correct the fields below.")
#         return render(request, self.template_name, {"form": form})


# def handler404(request, exception):
#     return render(request, "404.html", status=404)




from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.views import View
from django.utils import timezone
from django.conf import settings
from django.db.models import Count, Q, Sum


from django.contrib.flatpages.models import FlatPage
from content.models import BlogPost, Event
from tutorials.models import Tutorial
from coach.models import Coach
from sponsors.models import Sponsor
from partners.models import Partner

from subscribers.models import Subscriber
from newsletter.models import Newsletter
from .forms import ContactForm
from .utils import send_contact_notifications, send_newsletter_welcome
from .security import (
    check_global_rate_limit,
    check_rate_limit,
    generate_form_timestamp,
    validate_form_timestamp,
    validate_honeypot,
    validate_newsletter_bot_checks,
)


def _footer_context():
    """Return counter variables used by the footer template on every page."""
    try:
        from applications.models import EventApplication
        now = timezone.now()
        published = Event.objects.filter(published=True)
        try:
            total_attendees = (
                EventApplication.objects.filter(status="approved").count()
                or published.aggregate(s=Sum("expected_attendees"))["s"]
                or 0
            )
        except Exception:
            total_attendees = 0

        try:
            total_countries = (
                published.exclude(country="").values("country").distinct().count()
                or published.exclude(location="").values("location").distinct().count()
            ) or 0
        except Exception:
            total_countries = 0

        try:
            total_applicants = EventApplication.objects.count()
        except Exception:
            total_applicants = 0

        return {
            "total_upcoming_events": published.filter(start_date__gte=now).count(),
            "total_past_events":     published.filter(start_date__lt=now).count(),
            "total_applicants":      total_applicants,
            "total_attendees":       total_attendees,
            "total_countries":       total_countries,
        }
    except Exception:
        return {
            "total_upcoming_events": 0,
            "total_past_events": 0,
            "total_applicants": 0,
            "total_attendees": 0,
            "total_countries": 0,
        }


class HomeView(View):
    template_name = "core/home.html"

    def get(self, request):
        try:
            published_events = Event.objects.filter(published=True)
            upcoming_events  = published_events.filter(start_date__gte=timezone.now()).order_by("start_date")
        except Exception:
            published_events = Event.objects.none()
            upcoming_events  = Event.objects.none()

        try:
            total_events   = published_events.count()
        except Exception:
            total_events   = 0

        try:
            total_coaches  = Coach.objects.filter(active=True).count()
        except Exception:
            total_coaches  = 0

        try:
            total_cities   = (
                published_events
                .exclude(city="")
                .values("city")
                .distinct()
                .count()
            )
        except Exception:
            total_cities   = 0

        try:
            total_countries = (
                published_events
                .exclude(country="")
                .values("country")
                .distinct()
                .count()
            ) or (
                published_events
                .exclude(location="")
                .values("location")
                .distinct()
                .count()
            ) or 1
        except Exception:
            total_countries = 1

        try:
            blog_qs = BlogPost.objects.filter(published=True).order_by("-published_at")
            blog_posts_total = blog_qs.count()
            blog_list = list(blog_qs[:3])
        except Exception:
            blog_posts_total = 0
            blog_list = []

        try:
            tutorials_list = Tutorial.objects.filter(published=True).order_by("-created_at")[:3]
        except Exception:
            tutorials_list = []

        try:
            sponsors_qs = Sponsor.objects.filter(
                Q(created_by__is_superuser=True) | Q(created_by__isnull=True),
                active=True,
            )
            sponsors_total = sponsors_qs.count()
            sponsors_list = list(sponsors_qs[:4])
        except Exception:
            sponsors_total = 0
            sponsors_list = []

        try:
            partners_qs = Partner.objects.filter(
                Q(created_by__is_superuser=True) | Q(created_by__isnull=True),
                active=True,
            )
            partners_total = partners_qs.count()
            partners_list = list(partners_qs[:4])
        except Exception:
            partners_list = []
            partners_total = 0

        upcoming_list = list(upcoming_events)

        context = {
            "total_events":          total_events,
            "total_coaches":         total_coaches,
            "total_cities":          total_cities,
            "total_countries":       total_countries,
            "upcoming_events":       upcoming_list,
            "upcoming_events_total": len(upcoming_list),
            "blog_posts":            blog_list,
            "blog_posts_total":      blog_posts_total,
            "tutorials":             tutorials_list,
            "sponsors":              sponsors_list,
            "sponsors_total":        sponsors_total,
            "partners":              partners_list,
            "partners_total":        partners_total,
            "newsletter_form_ts":    generate_form_timestamp(),
        }
        context.update(_footer_context())
        return render(request, self.template_name, context)


class AboutView(View):
    template_name = "core/about.html"

    def get(self, request):
        flatpage = FlatPage.objects.filter(url="/about/").first()
        context = {"flatpage": flatpage}
        context.update(_footer_context())
        return render(request, self.template_name, context)


class ContactView(View):
    template_name = "core/contact.html"

    def get(self, request):
        from .forms import INTEREST_CHOICES

        initial = {}
        valid_interests = {key for key, _ in INTEREST_CHOICES}
        requested_interest = (request.GET.get("interest") or "").strip().lower()
        if requested_interest in valid_interests:
            initial["interest"] = requested_interest

        event_slug = request.GET.get("event")
        if event_slug:
            try:
                event = Event.objects.get(slug=event_slug, published=True)
                initial["interest"] = "attend"
                initial["message"] = f"I'm interested in attending the event: {event.title}"
            except Event.DoesNotExist:
                pass
        form = ContactForm(initial=initial)
        return render(request, self.template_name, {"form": form})

    def post(self, request):
        # 1. Rate limit check: Prevent brute-force floods (staff exempt)
        is_allowed, _ = check_rate_limit(request, "contact_form", max_requests=5, window_seconds=600)
        if not is_allowed:
            messages.error(request, "You have submitted too many requests recently. Please wait a few minutes before trying again.")
            return redirect("core:contact")

        # 2. Form validation first: Ensure human users see field errors if fields are empty
        form = ContactForm(request.POST)
        if not form.is_valid():
            messages.error(request, "There were errors with your submission. Please correct the fields below.")
            return render(request, self.template_name, {"form": form})

        # 3. Honeypot & signed timestamp speed-trap check:
        #    If hidden decoy fields were filled/omitted OR the form was submitted
        #    impossibly fast (<2.5s) / via direct bot POST, silently drop the request.
        if (
            "website" not in request.POST
            or not validate_honeypot(request, "website")
            or not validate_form_timestamp(request, "form_ts", min_seconds=2.5)
        ):
            messages.success(request, "Thanks! We'll be in touch soon.")
            return redirect("core:contact")

        # 3. Spam content, bot signature & duplicate detection filter
        raw_name = request.POST.get("name", "").strip()
        raw_message = request.POST.get("message", "").strip()
        email = request.POST.get("email", "").strip().lower()
        message_text = raw_message.lower()
        name = raw_name.lower()

        spam_keywords = [
            "search-pythonweekend", "seo rank", "increase traffic", "backlink",
            "casino", "viagra", "crypto", "marketing agency", "lead generation",
            "rank your", "telegram", "t.me/", "wa.me/", "whatsapp", "bit.ly/",
            "tinyurl.com", ".ru/", ".xyz/", "http://", "https://", "www.",
        ]
        is_spam = any(kw in email or kw in message_text or kw in name for kw in spam_keywords)

        # Single-word CamelCase bot names (e.g., "RobertRuche", "WilliamPhali", "FaustoBex")
        # or single-word gibberish messages with no spaces
        if not is_spam:
            if (" " not in raw_name and re.search(r"[a-z]+[A-Z][a-z]+", raw_name)) or len(raw_message.split()) < 2:
                is_spam = True

        if not is_spam and email:
            from .models import ContactMessage
            from datetime import timedelta
            recent_cutoff = timezone.now() - timedelta(hours=1)
            # Drop identical duplicate messages or rapid repeat submissions from same email
            duplicate_exists = (
                ContactMessage.objects.filter(email__iexact=email, message__iexact=raw_message).exists()
                or ContactMessage.objects.filter(email__iexact=email, created_at__gte=recent_cutoff).count() >= 2
            )
            if duplicate_exists:
                is_spam = True

        if is_spam:
            messages.success(request, "Thanks! We'll be in touch soon.")
            return redirect("core:contact")

        # Save the submission object
        contact_submission = form.save()
            
            # Fire off the email router! (Sends to staff only; auto-reflection to submitter is disabled)
        send_contact_notifications(contact_submission)
            
        messages.success(request, "Thanks! We'll be in touch soon.")
        return redirect("core:contact")



def handler404(request, exception):
    return render(request, "404.html", status=404)


def handler500(request):
    return render(request, "500.html", status=500)


def _is_valid_subscriber_email(email):
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email

    if not email or len(email) > 254 or any(c in email for c in ("\r", "\n", " ")):
        return False
    try:
        validate_email(email)
        return True
    except ValidationError:
        return False


def _is_ajax_request(request):
    return (
        request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or "application/json" in (request.headers.get("Accept") or "")
    )


def _newsletter_response(request, redirect_target, level, text, ok=True, status=200):
    if _is_ajax_request(request):
        from django.http import JsonResponse
        return JsonResponse({"ok": ok, "level": level, "message": text}, status=status)
    if level == "success":
        messages.success(request, text)
    elif level == "info":
        messages.info(request, text)
    else:
        messages.error(request, text)
    return redirect(redirect_target)


class SubscribeView(View):
    def post(self, request):
        referer = request.META.get("HTTP_REFERER")
        redirect_target = referer if referer else "core:home"

        # 1. Layered anti-bot checks (strict honeypots + 1s signed timestamp + JS proof)
        if not validate_newsletter_bot_checks(request, min_seconds=1.0, max_age=86400):
            # Silent drop: return neutral response without saving or sending email
            return _newsletter_response(request, redirect_target, "success", "Thanks for subscribing!", ok=True)

        # 2. Tighter per-IP rate limit (2/hour) + site-wide burst circuit-breaker (15/hour)
        is_allowed, _ = check_rate_limit(request, "newsletter_subscribe", max_requests=2, window_seconds=3600)
        if not is_allowed or not check_global_rate_limit("newsletter_subscribe", max_requests=15, window_seconds=3600):
            return _newsletter_response(
                request,
                redirect_target,
                "error",
                "Too many requests. Please try again later.",
                ok=False,
                status=429,
            )

        email = request.POST.get("email", "").strip().lower()
        if _is_valid_subscriber_email(email):
            subscriber = Subscriber.objects.filter(email__iexact=email).first()
            if not subscriber:
                subscriber = Subscriber.objects.create(email=email, is_active=True)
                send_newsletter_welcome(email, request=request)
                return _newsletter_response(
                    request,
                    redirect_target,
                    "success",
                    "Thanks for subscribing! Check your inbox for a welcome email.",
                    ok=True,
                )
            elif not subscriber.is_active:
                subscriber.is_active = True
                subscriber.save(update_fields=["is_active"])
                send_newsletter_welcome(email, request=request)
                return _newsletter_response(
                    request,
                    redirect_target,
                    "success",
                    "Welcome back! Your subscription to Python Weekend Dispatch has been reactivated.",
                    ok=True,
                )
            else:
                return _newsletter_response(
                    request,
                    redirect_target,
                    "info",
                    "You're already subscribed to our newsletter!",
                    ok=True,
                )

        return _newsletter_response(
            request,
            redirect_target,
            "error",
            "Please provide a valid email address.",
            ok=False,
            status=400,
        )


# ─── Phase 1 — New static pages ─────────────────────────────────────────────

class SupportView(View):
    template_name = "core/support.html"

    def get(self, request):
        flatpage = FlatPage.objects.filter(url__in=["/support/", "/support-us/"]).first()
        context = {
            "flatpage": flatpage,
            "upcoming_events": Event.objects.filter(published=True, start_date__gte=timezone.now()).order_by("start_date")[:6],
            "sponsors": Sponsor.objects.filter(active=True),
        }
        context.update(_footer_context())
        return render(request, self.template_name, context)


class PartnersView(View):
    template_name = "core/partners.html"

    def get(self, request):
        flatpage = FlatPage.objects.filter(url="/partners/").first()
        all_partners = Partner.objects.filter(active=True)
        global_partners = all_partners.filter(category="global")
        event_partners = all_partners.filter(category="event")
        community_partners = all_partners.filter(category="community_supporter")
        partner_categories = [
            {
                "key": "global",
                "badge": "Global Partner",
                "title": "Global Partners",
                "bg": "#16213E",
                "fg": "#FFFFFF",
                "accent": "#16213E",
                "summary": (
                    "Strategic organisations and foundations collaborating across multiple cities on "
                    "curriculum, developer tools, outreach, or year-round programme support."
                ),
            },
            {
                "key": "event",
                "badge": "Event Partner",
                "title": "Event Partners",
                "bg": "#FFD43B",
                "fg": "#16213E",
                "accent": "#FFB800",
                "summary": (
                    "Universities, innovation hubs, co-working spaces, and local organisations providing "
                    "venues, internet access, equipment, or on-the-ground hosting for city workshops."
                ),
            },
            {
                "key": "community_supporter",
                "badge": "Community Supporter",
                "title": "Community Supporters",
                "bg": "#306998",
                "fg": "#FFFFFF",
                "accent": "#306998",
                "summary": (
                    "Local developer groups, Python chapters, volunteer networks, and media partners "
                    "helping amplify workshops, recruit coaches, and welcome complete beginners."
                ),
            },
        ]
        context = {
            "flatpage":           flatpage,
            "global_partners":    global_partners,
            "event_partners":     event_partners,
            "community_partners": community_partners,
            "partner_categories": partner_categories,
        }
        context.update(_footer_context())
        return render(request, self.template_name, context)


class OrganiseView(View):
    template_name = "core/organise.html"

    def get(self, request):
        context = {}
        context.update(_footer_context())
        return render(request, self.template_name, context)


class ContributeView(View):
    template_name = "core/contribute.html"

    def get(self, request):
        flatpage = FlatPage.objects.filter(url="/contribute/").first()
        context = {"flatpage": flatpage}
        context.update(_footer_context())
        return render(request, self.template_name, context)


class ResourcesView(View):
    template_name = "core/resources.html"

    def get(self, request):
        flatpage = FlatPage.objects.filter(url="/resources/").first()
        from tutorials.models import Tutorial
        tutorials = Tutorial.objects.filter(published=True)
        context = {
            "flatpage": flatpage,
            "workshop_tutorials": tutorials.filter(slug="python-ai-tutorial") if hasattr(Tutorial, 'resource_type') else tutorials[:1],
            "organisers_manual":  tutorials.filter(resource_type="organisers_manual") if hasattr(Tutorial, 'resource_type') else None,
            "mentoring_guide":    tutorials.filter(resource_type="mentoring_guide") if hasattr(Tutorial, 'resource_type') else None,
            "extensions":         tutorials.filter(resource_type="extension") if hasattr(Tutorial, 'resource_type') else None,
        }
        context.update(_footer_context())
        return render(request, self.template_name, context)


class ResourceTutorialView(View):
    template_name = "core/resource_tutorial.html"

    def get(self, request):
        from tutorials.models import Tutorial
        tutorial_chapters = Tutorial.objects.filter(
            published=True,
            resource_type="workshop_tutorial"
        ).exclude(slug="python-ai-tutorial").order_by("id")
        context = {
            "tutorial_chapters": tutorial_chapters,
        }
        context.update(_footer_context())
        return render(request, self.template_name, context)


class ResourceManualView(View):
    template_name = "core/resource_manual.html"

    def get(self, request):
        context = {}
        context.update(_footer_context())
        return render(request, self.template_name, context)


class ResourceMentoringView(View):
    template_name = "core/resource_mentoring.html"

    def get(self, request):
        context = {}
        context.update(_footer_context())
        return render(request, self.template_name, context)


class ResourceExtensionsView(View):
    template_name = "core/resource_extensions.html"

    def get(self, request):
        context = {}
        context.update(_footer_context())
        return render(request, self.template_name, context)


class NewsletterView(View):
    template_name = "core/newsletter.html"

    def post(self, request):
        # 1. Layered anti-bot checks (strict honeypots + 1s signed timestamp + JS proof)
        if not validate_newsletter_bot_checks(request, min_seconds=1.0, max_age=86400):
            return _newsletter_response(
                request,
                "core:newsletter",
                "success",
                "You're subscribed! Welcome to the Python Weekend Dispatch.",
                ok=True,
            )

        # 2. Tighter per-IP rate limit (2/hour) + site-wide burst circuit-breaker (15/hour)
        is_allowed, _ = check_rate_limit(request, "newsletter_subscribe", max_requests=2, window_seconds=3600)
        if not is_allowed or not check_global_rate_limit("newsletter_subscribe", max_requests=15, window_seconds=3600):
            return _newsletter_response(
                request,
                "core:newsletter",
                "error",
                "Too many requests. Please try again later.",
                ok=False,
                status=429,
            )

        email = request.POST.get("email", "").strip().lower()
        if _is_valid_subscriber_email(email):
            subscriber = Subscriber.objects.filter(email__iexact=email).first()
            if not subscriber:
                subscriber = Subscriber.objects.create(email=email, is_active=True)
                send_newsletter_welcome(email, request=request)
                return _newsletter_response(
                    request,
                    "core:newsletter",
                    "success",
                    "You're subscribed! Welcome to the Python Weekend Dispatch.",
                    ok=True,
                )
            elif not subscriber.is_active:
                subscriber.is_active = True
                subscriber.save(update_fields=["is_active"])
                send_newsletter_welcome(email, request=request)
                return _newsletter_response(
                    request,
                    "core:newsletter",
                    "success",
                    "Welcome back! Your subscription to Python Weekend Dispatch has been reactivated.",
                    ok=True,
                )
            else:
                return _newsletter_response(
                    request,
                    "core:newsletter",
                    "info",
                    "You're already subscribed to our newsletter!",
                    ok=True,
                )

        return _newsletter_response(
            request,
            "core:newsletter",
            "error",
            "Please provide a valid email address.",
            ok=False,
            status=400,
        )

    def get(self, request):
        past_editions = Newsletter.objects.filter(sent_at__isnull=False).order_by("-sent_at")
        context = {
            "past_editions": past_editions,
            "newsletter_form_ts": generate_form_timestamp(),
        }
        context.update(_footer_context())
        return render(request, self.template_name, context)


class NewsletterUnsubscribeView(View):
    """
    Handles 1-click unsubscribe links embedded in all dispatch emails,
    plus token-verified self-service re-subscription for existing subscribers only.
    """
    template_name = "core/unsubscribed.html"

    def get(self, request, token=None):
        from .utils import verify_unsubscribe_token
        target_token = token or request.GET.get("token", "").strip()
        email = None
        status = "form"

        if target_token:
            email = verify_unsubscribe_token(target_token)
            if email:
                Subscriber.objects.filter(email__iexact=email).update(is_active=False)
                status = "success"
            else:
                status = "invalid"

        context = {
            "email": email,
            "status": status,
            "token": target_token,
        }
        context.update(_footer_context())
        return render(request, self.template_name, context)

    def post(self, request, token=None):
        from .utils import generate_unsubscribe_token, verify_unsubscribe_token

        is_allowed, _ = check_rate_limit(request, "newsletter_unsubscribe", max_requests=5, window_seconds=600)
        if not is_allowed:
            messages.error(request, "Too many requests. Please try again later.")
            return redirect("core:newsletter_unsubscribe")

        action = request.POST.get("action", "").strip()
        email = request.POST.get("email", "").strip().lower()

        if action == "resubscribe":
            # Prevent list-bombing backdoor: resubscribe requires a valid signed token
            # matching an EXISTING subscriber record (never creates brand-new subscribers).
            submitted_token = (token or request.POST.get("token", "")).strip()
            verified_email = verify_unsubscribe_token(submitted_token) if submitted_token else None
            if not verified_email or (email and verified_email.lower() != email):
                messages.error(request, "Invalid or expired re-subscribe link. Please subscribe from the newsletter page.")
                return redirect("core:newsletter")

            sub = Subscriber.objects.filter(email__iexact=verified_email).first()
            if not sub:
                messages.error(request, "No existing subscription was found for that link. Please subscribe from the newsletter page.")
                return redirect("core:newsletter")

            if not sub.is_active:
                sub.is_active = True
                sub.save(update_fields=["is_active"])
                send_newsletter_welcome(verified_email, request=request)
            messages.success(request, "You have successfully re-subscribed! Welcome back to Python Weekend Dispatch.")
            return redirect("core:newsletter")

        # Manual email unsubscribe
        if _is_valid_subscriber_email(email):
            updated = Subscriber.objects.filter(email__iexact=email).update(is_active=False)
            resub_token = generate_unsubscribe_token(email) if updated else ""
            context = {
                "email": email,
                "status": "success",
                "token": resub_token,
            }
            context.update(_footer_context())
            return render(request, self.template_name, context)

        messages.error(request, "Please enter a valid email address.")
        return redirect("core:newsletter_unsubscribe")


class FAQView(View):
    template_name = "core/faq.html"

    def get(self, request):
        flatpage = FlatPage.objects.filter(url="/faq/").first()
        context = {"flatpage": flatpage}
        context.update(_footer_context())
        return render(request, self.template_name, context)


class CoCView(View):
    template_name = "core/coc.html"

    def get(self, request):
        flatpage = FlatPage.objects.filter(url="/code-of-conduct/").first()
        context = {"flatpage": flatpage}
        context.update(_footer_context())
        return render(request, self.template_name, context)


class JobsView(View):
    template_name = "core/jobs.html"

    def get(self, request):
        flatpage = FlatPage.objects.filter(url="/jobs/").first()
        context = {"flatpage": flatpage}
        context.update(_footer_context())
        return render(request, self.template_name, context)


class PrivacyView(View):
    template_name = "flatpages/default.html"

    def get(self, request):
        from .legal_content import PRIVACY_CONTENT, PRIVACY_TITLE
        flatpage = FlatPage.objects.filter(url="/privacy/").first() or {
            "title": PRIVACY_TITLE,
            "content": PRIVACY_CONTENT,
        }
        context = {"flatpage": flatpage, "is_privacy": True}
        context.update(_footer_context())
        return render(request, self.template_name, context)


class TermsView(View):
    template_name = "flatpages/default.html"

    def get(self, request):
        from .legal_content import TERMS_CONTENT, TERMS_TITLE
        flatpage = FlatPage.objects.filter(url="/terms/").first() or {
            "title": TERMS_TITLE,
            "content": TERMS_CONTENT,
        }
        context = {"flatpage": flatpage, "is_terms": True}
        context.update(_footer_context())
        return render(request, self.template_name, context)


import os
import re
from django.http import StreamingHttpResponse, Http404

class VideoStreamView(View):
    """Serve MP4 video with HTTP 206 Partial Content (Byte Range) support for seamless video playback."""
    def get(self, request):
        video_path = settings.BASE_DIR / "static" / "video" / "VID-20260523-WA0061.mp4"
        if not os.path.exists(video_path):
            raise Http404("Video file not found")

        file_size = os.path.getsize(video_path)
        range_header = request.META.get("HTTP_RANGE", "").strip()

        range_match = re.match(r"bytes=(\d+)-(\d+)?", range_header) if range_header else None

        if range_match:
            first_byte = int(range_match.group(1))
            last_byte = int(range_match.group(2)) if range_match.group(2) else file_size - 1
            if first_byte >= file_size:
                first_byte = file_size - 1
            length = last_byte - first_byte + 1

            def file_iterator(file_name, offset, len_bytes, chunk_size=8192):
                with open(file_name, "rb") as f:
                    f.seek(offset)
                    remaining = len_bytes
                    while remaining > 0:
                        read_len = min(remaining, chunk_size)
                        data = f.read(read_len)
                        if not data:
                            break
                        remaining -= len(data)
                        yield data

            response = StreamingHttpResponse(
                file_iterator(str(video_path), first_byte, length),
                status=206,
                content_type="video/mp4"
            )
            response["Content-Range"] = f"bytes {first_byte}-{last_byte}/{file_size}"
            response["Content-Length"] = str(length)
            response["Accept-Ranges"] = "bytes"
            return response
        else:
            def full_file_iterator(file_name, chunk_size=8192):
                with open(file_name, "rb") as f:
                    while True:
                        data = f.read(chunk_size)
                        if not data:
                            break
                        yield data

            response = StreamingHttpResponse(
                full_file_iterator(str(video_path)),
                content_type="video/mp4"
            )
            response["Content-Length"] = str(file_size)
            response["Accept-Ranges"] = "bytes"
            return response