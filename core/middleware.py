from urllib.parse import unquote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.utils import timezone

TZ_COOKIE_NAME = "pw_tz"


class BrowserTimezoneMiddleware:
    """Activate the visitor's IANA timezone from the `pw_tz` cookie, falling back to settings.TIME_ZONE."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        raw_tz = request.COOKIES.get(TZ_COOKIE_NAME, "")
        activated = False
        if raw_tz:
            tz_name = unquote(raw_tz).strip()
            if (
                0 < len(tz_name) <= 64
                and ".." not in tz_name
                and "\\" not in tz_name
                and "\x00" not in tz_name
                and not tz_name.startswith("/")
            ):
                try:
                    timezone.activate(ZoneInfo(tz_name))
                    activated = True
                except (ZoneInfoNotFoundError, KeyError, ValueError, OSError):
                    activated = False
        if not activated:
            timezone.deactivate()
        return self.get_response(request)
