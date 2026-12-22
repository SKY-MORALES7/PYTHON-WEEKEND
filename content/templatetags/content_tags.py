"""
content_tags
────────────
Custom template tags for the content app.

Usage in templates:

    {% load content_tags %}

    {# Fetch a page content value by key #}
    {% get_content "home_hero_headline" as hero_text %}
    <h1>{{ hero_text|default:"We inspire everyone to fall in love with programming." }}</h1>

    {# Fetch top-level menu items for a position (with children pre-fetched) #}
    {% get_menu "header" as header_menu %}
    {% for item in header_menu %}
      ...
    {% endfor %}

    {# Fetch the footer config singleton #}
    {% get_footer_config as footer_cfg %}
    <p>{{ footer_cfg.tagline }}</p>
"""

from django import template
from django.core.cache import cache
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()


@register.filter
def linkify_codecampus(value, custom_url=None):
    """
    Replace the plain text 'Code Campus International' or 'Code Campus' in a copyright string
    with a clickable link to the official site. The URL can be passed dynamically.
    Output is marked safe so the anchor tag renders correctly.
    """
    safe_value = escape(value)
    url = custom_url if custom_url else "https://codecampus.com.ng/"
    link_intl = (
        f'<a href="{escape(url)}" target="_blank" rel="noopener" '
        'class="text-sky-400 hover:text-shield-ice transition-colors font-bold">Code Campus International</a>'
    )
    if "Code Campus International" in safe_value:
        return mark_safe(safe_value.replace("Code Campus International", link_intl))

    link = (
        f'<a href="{escape(url)}" target="_blank" rel="noopener" '
        'class="text-sky-400 hover:text-shield-ice transition-colors font-bold">Code Campus</a>'
    )
    return mark_safe(safe_value.replace("Code Campus", link))


@register.filter
def parse_faqs(text):
    """
    Parses Q&A pairs from text formatted as:
    Q: Question here
    A: Answer here
    """
    if not text:
        return []
        
    pairs = []
    current_q = None
    current_a = []
    
    # Clean up HTML tags if user accidentally pastes HTML
    from django.utils.html import strip_tags
    import re
    
    # Replace common block tags with newlines before stripping to preserve line breaks
    text = re.sub(r'<(p|br|div|h[1-6])[^>]*>', '\n', text)
    clean_text = strip_tags(text)
    
    for line in clean_text.splitlines():
        line = line.strip()
        if line.startswith("Q:"):
            if current_q:
                pairs.append({'q': current_q, 'a': " ".join(current_a).strip()})
            current_q = line[2:].strip()
            current_a = []
        elif line.startswith("A:") and current_q:
            current_a.append(line[2:].strip())
        elif line and current_q:
            current_a.append(line)
            
    if current_q:
        pairs.append({'q': current_q, 'a': " ".join(current_a).strip()})
        
    return pairs

# ─── helpers ─────────────────────────────────────────────────────────────────

def _get_content_maps(request=None):
    """
    Return a tuple of (text_map, image_map) for all PageContent rows.
    Memoized per HTTP request so edits in Admin take effect immediately
    across all Gunicorn workers with at most 1 query per request.
    """
    if request is not None and hasattr(request, "_pw_page_content_maps"):
        return request._pw_page_content_maps
    text_map = {}
    image_map = {}
    try:
        from content.models import PageContent
        for row in PageContent.objects.all():
            text_map[row.key] = row.value
            if row.image:
                try:
                    image_map[row.key] = row.image.url
                except Exception:
                    pass
    except Exception:
        pass
    maps = (text_map, image_map)
    if request is not None:
        request._pw_page_content_maps = maps
    return maps


def _get_content_map(request=None):
    return _get_content_maps(request=request)[0]


class MenuItemFallback:
    def __init__(self, label, url, child_items=None, open_in_new_tab=False):
        self.label = label
        self.url = url
        self.child_items = child_items or []
        self.open_in_new_tab = open_in_new_tab
        self.is_current = False


_NAV_ALIAS_GROUPS = (
    ("/events", "/content/events"),
    ("/blog", "/content/blog"),
    ("/applications/organize", "/organize", "/organise", "/apply/organize", "/apply/organise"),
    ("/support", "/support-us"),
    ("/code-of-conduct", "/coc"),
)


def _normalize_nav_path(raw_url):
    if not raw_url:
        return ""
    cleaned = raw_url.strip()
    if not cleaned or cleaned == "#" or cleaned.startswith(("mailto:", "tel:", "javascript:")):
        return ""
    if cleaned.startswith(("http://", "https://")):
        from urllib.parse import urlparse
        parsed = urlparse(cleaned)
        host = (parsed.netloc or "").lower()
        if "pythonweekend" not in host and not host.startswith(("127.0.0.1", "localhost")):
            return ""
        path = parsed.path or "/"
    else:
        path = cleaned.split("?", 1)[0].split("#", 1)[0].strip()
        if not path:
            return ""
        if not path.startswith("/"):
            path = "/" + path
    if path != "/":
        path = path.rstrip("/")
    return path.lower()


def _url_matches_current_path(menu_url, current_path):
    target = _normalize_nav_path(menu_url)
    current = _normalize_nav_path(current_path)
    if not target or not current:
        return False
    if target == "/":
        return current == "/"

    candidates = [target]
    for group in _NAV_ALIAS_GROUPS:
        if target in group:
            candidates = list(group)
            break

    for prefix in candidates:
        if current == prefix or current.startswith(prefix + "/"):
            return True
    return False


def _attach_active_flags(menu_items, current_path):
    for item in menu_items:
        children = getattr(item, "child_items", None) or []
        child_active = False
        for child in children:
            child.is_current = _url_matches_current_path(getattr(child, "url", ""), current_path)
            if child.is_current:
                child_active = True
        item.is_current = child_active or _url_matches_current_path(getattr(item, "url", ""), current_path)


def _get_default_header_menu():
    return [
        MenuItemFallback("Home", "/"),
        MenuItemFallback("Events", "/events/"),
        MenuItemFallback("Volunteer", "#", [
            MenuItemFallback("Organise a Workshop", "/applications/organize/"),
            MenuItemFallback("Become a Coach", "/coaches/"),
            MenuItemFallback("Contribute", "/contribute/"),
        ]),
        MenuItemFallback("Resources", "/resources/"),
        MenuItemFallback("Support Us", "#", [
            MenuItemFallback("Support a Workshop", "/support/"),
            MenuItemFallback("Our Partners", "/partners/"),
            MenuItemFallback("Corporate Sponsorships", "/sponsors/"),
        ]),
        MenuItemFallback("What's New?", "#", [
            MenuItemFallback("Our Blog", "/content/blog/"),
            MenuItemFallback("Newsletter", "/newsletter/"),
        ]),
        MenuItemFallback("Contact Us", "/contact/"),
    ]


def _seed_header_menu_items_to_db():
    try:
        from content.models import WebsiteMenuItem
        if WebsiteMenuItem.objects.filter(position="header").exists():
            return
        WebsiteMenuItem.objects.create(label="Home", url="/", position="header", order=1)
        WebsiteMenuItem.objects.create(label="Events", url="/events/", position="header", order=2)

        s2 = WebsiteMenuItem.objects.create(label="Volunteer", url="#", position="header", order=3)
        WebsiteMenuItem.objects.create(label="Organise a Workshop", url="/applications/organize/", position="header", order=1, parent=s2)
        WebsiteMenuItem.objects.create(label="Become a Coach", url="/coaches/", position="header", order=2, parent=s2)
        WebsiteMenuItem.objects.create(label="Contribute", url="/contribute/", position="header", order=3, parent=s2)

        WebsiteMenuItem.objects.create(label="Resources", url="/resources/", position="header", order=4)

        s4 = WebsiteMenuItem.objects.create(label="Support Us", url="#", position="header", order=5)
        WebsiteMenuItem.objects.create(label="Support a Workshop", url="/support/", position="header", order=1, parent=s4)
        WebsiteMenuItem.objects.create(label="Our Partners", url="/partners/", position="header", order=2, parent=s4)
        WebsiteMenuItem.objects.create(label="Corporate Sponsorships", url="/sponsors/", position="header", order=3, parent=s4)

        s5 = WebsiteMenuItem.objects.create(label="What's New?", url="#", position="header", order=6)
        WebsiteMenuItem.objects.create(label="Our Blog", url="/content/blog/", position="header", order=1, parent=s5)
        WebsiteMenuItem.objects.create(label="Newsletter", url="/newsletter/", position="header", order=2, parent=s5)

        WebsiteMenuItem.objects.create(label="Contact Us", url="/contact/", position="header", order=7)
    except Exception:
        pass


def _get_menu_items(position, request=None):
    """
    Return top-level active menu items for `position`, each with its active
    children pre-loaded as a list attached to `.child_items`.
    Memoized per HTTP request so toggling items active/inactive in Admin
    updates immediately across all Gunicorn workers.
    """
    req_attr = f"_pw_menu_{position}"
    if request is not None and hasattr(request, req_attr):
        return getattr(request, req_attr)

    try:
        from content.models import WebsiteMenuItem
        top_level = list(
            WebsiteMenuItem.objects.filter(
                position=position,
                parent__isnull=True,
                is_active=True,
            ).order_by("order", "label")
        )
        if not top_level and position == "header" and not WebsiteMenuItem.objects.filter(position="header").exists():
            _seed_header_menu_items_to_db()
            top_level = list(
                WebsiteMenuItem.objects.filter(
                    position=position,
                    parent__isnull=True,
                    is_active=True,
                ).order_by("order", "label")
            )

        # Attach children to each top-level item
        if top_level:
            all_children = WebsiteMenuItem.objects.filter(
                position=position,
                parent__in=top_level,
                is_active=True,
            ).order_by("order", "label").select_related("parent")

            children_map = {}
            for child in all_children:
                children_map.setdefault(child.parent_id, []).append(child)

            for item in top_level:
                item.child_items = children_map.get(item.pk, [])
        result = top_level
    except Exception:
        result = []

    if not result and position == "header":
        try:
            from content.models import WebsiteMenuItem
            if not WebsiteMenuItem.objects.filter(position="header").exists():
                result = _get_default_header_menu()
        except Exception:
            result = _get_default_header_menu()

    if position == "header":
        current_path = (
            (getattr(request, "_pw_active_nav_override", None) or getattr(request, "path", ""))
            if request is not None
            else ""
        )
        _attach_active_flags(result, current_path)

    if request is not None:
        setattr(request, req_attr, result)
    return result


def _get_footer_config(request=None):
    """Return the FooterConfig singleton (or None), memoized per HTTP request."""
    if request is not None and hasattr(request, "_pw_footer_config"):
        return request._pw_footer_config
    try:
        from content.models import FooterConfig
        cfg = FooterConfig.objects.first()
    except Exception:
        cfg = None
    if request is not None:
        request._pw_footer_config = cfg
    return cfg


# ─── template tags ────────────────────────────────────────────────────────────

@register.simple_tag(takes_context=True)
def get_content(context, key):
    """
    Return the PageContent value for the given key.
    If the key doesn't exist, return empty string.
    """
    from django.utils import timezone
    request = context.get("request") if context else None
    mapping = _get_content_map(request=request)
    val = mapping.get(key, "")
    if isinstance(val, str) and "{year}" in val:
        return val.replace("{year}", str(timezone.now().year))
    return val


@register.simple_tag(takes_context=True)
def get_content_image(context, key):
    """
    Return the uploaded image URL for an image-type PageContent row,
    or empty string if none is uploaded (so templates fall back to static default).
    """
    request = context.get("request") if context else None
    image_map = _get_content_maps(request=request)[1]
    return image_map.get(key, "")


@register.simple_tag(takes_context=True)
def get_menu(context, position):
    """
    Fetch top-level active menu items for a position ("header" or "footer").
    Each item has a `.child_items` list of its active children.
    """
    request = context.get("request") if context else None
    return _get_menu_items(position, request=request)


@register.simple_tag(takes_context=True)
def get_footer_config(context):
    """
    Fetch the FooterConfig singleton.
    """
    request = context.get("request") if context else None
    return _get_footer_config(request=request)


@register.simple_tag
def get_footer_columns(footer_items):
    """
    Group a list of footer menu items by their footer_column field.
    Returns a list of (column_name, [items]) tuples, preserving insertion order.

    Usage:
        {% get_menu "footer" as footer_menu %}
        {% get_footer_columns footer_menu as columns %}
        {% for col_name, col_items in columns %}
          <h4>{{ col_name }}</h4>
          {% for item in col_items %}<a href="{{ item.url }}">{{ item.label }}</a>{% endfor %}
        {% endfor %}
    """
    columns = {}
    order = []
    for item in footer_items:
        col = item.footer_column or "Other"
        if col not in columns:
            columns[col] = []
            order.append(col)
        columns[col].append(item)
    return [(col, columns[col]) for col in order]
