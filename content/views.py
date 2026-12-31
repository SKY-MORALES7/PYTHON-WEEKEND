import json
from django.views.generic import ListView, DetailView
from django.views import View
from django.utils import timezone
from django.http import HttpResponse

from .models import BlogPost, Event


class BlogListView(ListView):
    model = BlogPost
    template_name = "content/blog_list.html"
    paginate_by = 9

    def get_queryset(self):
        return BlogPost.objects.filter(published=True).order_by("-published_at")


class BlogDetailView(DetailView):
    model = BlogPost
    template_name = "content/blog_detail.html"
    context_object_name = "post"

    def get_queryset(self):
        return BlogPost.objects.filter(published=True)





class EventListView(ListView):
    model = Event
    template_name = "content/event_list.html"
    paginate_by = 9

    def get_queryset(self):
        now = timezone.now()
        return Event.objects.filter(published=True, start_date__gte=now).order_by("start_date")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()
        context["past_events"] = Event.objects.filter(published=True, start_date__lt=now).order_by("-start_date")
        return context


class EventDetailView(DetailView):
    model = Event
    template_name = "content/event_detail.html"
    context_object_name = "event"

    def get_queryset(self):
        return Event.objects.filter(published=True)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Populate mentors, sponsors, and partners using the through-models
        context["event_mentors"]    = self.object.event_coaches.select_related("coach").all()
        context["event_sponsors"]   = self.object.event_sponsors.select_related("sponsor").all()
        context["event_partners"]   = self.object.event_partners.select_related("partner").all()
        
        # Organisers are currently tied to the OrganizerApplication or User model, 
        # so for now we leave it empty if no dedicated model exists for displaying them.
        context["event_organisers"] = []
        
        from applications.models import Form
        context["application_form"] = Form.objects.filter(event=self.object, is_open=True).first()

        event_photos = [p for p in self.object.photos.all() if p.image]
        context["event_photos"] = event_photos
        context["event_photos_count"] = len(event_photos)
        context["use_photo_marquee"] = len(event_photos) >= 5
        context["marquee_duration"] = max(24, len(event_photos) * 5)
        context["event_photos_data"] = [
            {
                "url": photo.image.url,
                "alt": f"{self.object.title} — Photo {idx + 1}",
            }
            for idx, photo in enumerate(event_photos)
        ]
        return context


class EventPreviewView(EventDetailView):
    """Private preview of an Event (draft or published) for its owner and superadmins only."""

    def get_queryset(self):
        return Event.objects.all()

    def dispatch(self, request, *args, **kwargs):
        from django.contrib.auth.views import redirect_to_login
        from django.http import Http404
        from django.shortcuts import get_object_or_404
        from django.urls import reverse

        if not request.user.is_authenticated:
            return redirect_to_login(
                request.get_full_path(),
                login_url=reverse("admin:login"),
            )

        event = get_object_or_404(Event, pk=kwargs.get("pk"))
        if not event.can_preview(request.user):
            raise Http404("Event not found.")

        response = super().dispatch(request, *args, **kwargs)
        response["X-Robots-Tag"] = "noindex, nofollow"
        response["Cache-Control"] = "no-store"
        return response

    def get_context_data(self, **kwargs):
        from django.urls import reverse

        context = super().get_context_data(**kwargs)
        checks = self.object.readiness_checks()
        context["preview_mode"] = True
        context["readiness_checks"] = checks
        context["readiness_passed"] = sum(1 for _, ok, _ in checks if ok)
        context["readiness_total"] = len(checks)
        context["admin_change_url"] = reverse(
            "admin:content_event_change", args=[self.object.pk]
        )
        if not context.get("application_form"):
            from applications.models import Form
            context["preview_application_form"] = Form.objects.filter(event=self.object).first()
        else:
            context["preview_application_form"] = context["application_form"]
        return context


# ─── Phase 3: Event Map ───────────────────────────────────────────────────────

class EventMapView(View):
    template_name = "content/event_map.html"

    def get(self, request):
        from django.shortcuts import render
        all_events = Event.objects.filter(published=True).order_by("start_date")
        now = timezone.now()

        # Build a JSON-serialisable list for Leaflet
        map_events = []
        for e in all_events:
            if e.latitude is not None and e.longitude is not None:
                try:
                    lat_val = float(e.latitude)
                    lng_val = float(e.longitude)
                    map_events.append({
                        "title":     e.title,
                        "city":      e.city or e.title,
                        "country":   e.country or "",
                        "date":      e.start_date.strftime("%d %b %Y") if e.start_date else "",
                        "url":       f"/content/events/{e.slug}/",
                        "lat":       lat_val,
                        "lng":       lng_val,
                        "upcoming":  e.start_date >= now if e.start_date else True,
                    })
                except (ValueError, TypeError):
                    pass

        context = {
            "all_events":          all_events,
            "map_events_json":     json.dumps(map_events),
            "total_events":        all_events.count(),
            "has_map_pins":        len(map_events) > 0,
            "has_upcoming_events": all_events.filter(start_date__gte=now).exists(),
        }
        return render(request, self.template_name, context)


# ─── Phase 3: ICAL export ────────────────────────────────────────────────────

class EventICALView(View):
    """Generates an RFC 5545 iCalendar feed of all upcoming published events."""

    def get(self, request):
        now = timezone.now()
        events = Event.objects.filter(published=True, start_date__gte=now).order_by("start_date")

        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Python Weekend//pythonweekend.org//EN",
            "CALSCALE:GREGORIAN",
            "METHOD:PUBLISH",
            "X-WR-CALNAME:Python Weekend Events",
            "X-WR-CALDESC:Upcoming Python Weekend workshops",
            "X-WR-TIMEZONE:UTC",
        ]

        for e in events:
            dtstart = e.start_date.strftime("%Y%m%dT%H%M%SZ")
            dtend   = e.end_date.strftime("%Y%m%dT%H%M%SZ") if e.end_date else dtstart
            uid     = f"{e.slug}@pythonweekend.org"
            summary = self._ical_escape(e.title)
            location = self._ical_escape(e.venue_name or e.location or e.city or "")
            description = self._ical_escape(
                e.description[:200] if e.description else
                f"Python Weekend workshop in {e.city or e.location}. Free for selected participants."
            )
            url = f"https://pythonweekend.org/content/events/{e.slug}/"

            lines += [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTART:{dtstart}",
                f"DTEND:{dtend}",
                f"SUMMARY:{summary}",
                f"LOCATION:{location}",
                f"DESCRIPTION:{description}",
                f"URL:{url}",
                "END:VEVENT",
            ]

        lines.append("END:VCALENDAR")
        cal_content = "\r\n".join(lines) + "\r\n"

        response = HttpResponse(cal_content, content_type="text/calendar; charset=utf-8")
        response["Content-Disposition"] = 'inline; filename="python-weekend-events.ics"'
        return response

    @staticmethod
    def _ical_escape(text):
        """Escape special characters for iCalendar fields."""
        return (
            str(text)
            .replace("\\", "\\\\")
            .replace(";", "\\;")
            .replace(",", "\\,")
            .replace("\n", "\\n")
        )


class EventShortUrlRedirectView(View):
    """Resolve short root-level URLs like /abuja/ or /python-weekend-abuja/ to /content/events/<slug>/."""

    @staticmethod
    def _pick_best_event(events, now):
        from datetime import datetime, timezone as dt_timezone

        upcoming = sorted(
            (e for e in events if e.start_date and e.start_date >= now),
            key=lambda e: e.start_date,
        )
        if upcoming:
            return upcoming[0]
        past = sorted(
            events,
            key=lambda e: e.start_date or datetime.min.replace(tzinfo=dt_timezone.utc),
            reverse=True,
        )
        return past[0] if past else None

    @staticmethod
    def _token_match(text, key):
        """Return True if slugified `key` equals or appears as a whole hyphen-delimited segment."""
        from django.utils.text import slugify

        slug_val = slugify(text or "")
        if not slug_val:
            return False
        if slug_val == key:
            return True
        return f"-{key}-" in f"-{slug_val}-"

    def _render_event(self, request, event):
        request._pw_active_nav_override = "/events/"
        return EventDetailView.as_view()(request, slug=event.slug)

    def get(self, request, event_key):
        from django.contrib.flatpages.models import FlatPage
        from django.contrib.sites.shortcuts import get_current_site
        from django.http import Http404
        from django.utils.text import slugify

        normalized = slugify(event_key or "")
        if not normalized:
            raise Http404("Event not found.")

        # Never shadow an existing FlatPage at /<event_key>/
        try:
            site = get_current_site(request)
            if FlatPage.objects.filter(sites=site, url=f"/{event_key}/").exists():
                raise Http404("Deferred to FlatPage.")
        except Http404:
            raise
        except Exception:
            pass

        published = list(Event.objects.filter(published=True))
        if not published:
            raise Http404("Event not found.")

        now = timezone.now()

        # 1. Exact slug match (e.g. /python-weekend-abuja/)
        exact_slug = [e for e in published if (e.slug or "").lower() == normalized]
        if exact_slug:
            return self._render_event(request, self._pick_best_event(exact_slug, now))

        # 2. Prefixed slug match (e.g. /abuja/ -> python-weekend-abuja or python-weekend-abuja-2)
        prefixed_key = f"python-weekend-{normalized}"
        prefixed_exact = [e for e in published if (e.slug or "").lower() == prefixed_key]
        if prefixed_exact:
            return self._render_event(request, self._pick_best_event(prefixed_exact, now))

        prefixed_edition = [
            e for e in published
            if (e.slug or "").lower().startswith(f"{prefixed_key}-")
        ]
        if prefixed_edition:
            return self._render_event(request, self._pick_best_event(prefixed_edition, now))

        # 3. Exact slugified city match (e.g. city="Abuja")
        city_exact = [e for e in published if slugify(e.city or "") == normalized]
        if city_exact:
            return self._render_event(request, self._pick_best_event(city_exact, now))

        # 4. Whole-segment match on city, slug, or title (e.g. city="FCT - Abuja")
        segment_matches = [
            e for e in published
            if self._token_match(e.city, normalized)
            or self._token_match(e.slug, normalized)
            or self._token_match(e.title, normalized)
        ]
        if segment_matches:
            return self._render_event(request, self._pick_best_event(segment_matches, now))

        raise Http404("Event not found.")
