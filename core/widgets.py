from django.contrib.admin.widgets import AdminFileWidget
from django.utils.html import format_html
from django.utils.safestring import mark_safe


class AdminImagePreviewWidget(AdminFileWidget):
    """
    Reusable Django Admin ImageField widget that renders:
      - A crisp thumbnail preview of the currently saved image (with lazy loading),
      - An instant live preview via static/js/admin_image_preview.js when a new
        file is picked before clicking Save (runs purely in browser memory).
    """

    class Media:
        js = ("js/admin_image_preview.js",)

    def render(self, name, value, attrs=None, renderer=None):
        file_input_html = super().render(name, value, attrs=attrs, renderer=renderer)
        img_url = ""
        if value and hasattr(value, "url"):
            try:
                img_url = value.url
            except Exception:
                img_url = ""

        if img_url:
            preview_html = format_html(
                '<div class="pw-img-preview-box" style="margin-bottom:8px;">'
                '<a href="{0}" target="_blank" rel="noopener" title="Open full image">'
                '<img src="{0}" alt="Current image preview" loading="lazy" class="pw-admin-img-preview" '
                'style="display:block;max-height:140px;max-width:260px;object-fit:contain;background:#f8fafc;'
                'padding:4px;border:2px solid #16213e;box-shadow:3px 3px 0 #16213e;" />'
                "</a></div>",
                img_url,
            )
        else:
            preview_html = mark_safe(
                '<div class="pw-img-preview-box" style="margin-bottom:8px;display:none;">'
                '<img src="" alt="Selected image preview" class="pw-admin-img-preview" '
                'style="display:block;max-height:140px;max-width:260px;object-fit:contain;background:#f8fafc;'
                'padding:4px;border:2px solid #16213e;box-shadow:3px 3px 0 #16213e;" />'
                "</div>"
            )

        return format_html('<div class="pw-img-preview-wrap">{}{}</div>', preview_html, file_input_html)


def render_admin_list_thumbnail(image_field, alt="", fit="contain"):
    """Compact lazy-loaded thumbnail helper for Django Admin list_display columns."""
    if image_field:
        try:
            url = image_field.url
            return format_html(
                '<img src="{}" alt="{}" loading="lazy" '
                'style="height:34px;width:48px;object-fit:{};background:#f8fafc;padding:2px;'
                'border:1.5px solid #16213e;vertical-align:middle;" />',
                url,
                alt,
                fit,
            )
        except Exception:
            pass
    return mark_safe('<span style="color:#94a3b8;font-size:12px;">—</span>')

