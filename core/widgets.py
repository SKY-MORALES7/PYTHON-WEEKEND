import os

from django import forms
from django.contrib.admin.widgets import AdminFileWidget
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.utils.html import format_html
from django.utils.safestring import mark_safe

ADMIN_IMAGE_MAX_MB = 8
ADMIN_IMAGE_MAX_BYTES = ADMIN_IMAGE_MAX_MB * 1024 * 1024  # 8 MB (safely below Cloudinary 10 MB cap)
ADMIN_IMAGE_ALLOWED_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif")


def validate_admin_image_upload(file_obj, max_mb=ADMIN_IMAGE_MAX_MB):
    """Validate newly uploaded admin images (format & max size) before reaching Cloudinary."""
    if not file_obj:
        return

    name = getattr(file_obj, "name", "") or ""
    ext = os.path.splitext(name)[1].lower()
    if ext and ext not in ADMIN_IMAGE_ALLOWED_EXTS:
        raise ValidationError(
            "Unsupported image format. Please upload a JPG, PNG, WebP, or GIF image."
        )

    raw_file = getattr(file_obj, "file", file_obj)
    if isinstance(raw_file, UploadedFile) or isinstance(file_obj, UploadedFile):
        size = getattr(file_obj, "size", 0) or 0
        max_bytes = max_mb * 1024 * 1024
        if size > max_bytes:
            actual_mb = size / (1024 * 1024)
            raise ValidationError(
                f"Image is too large ({actual_mb:.1f} MB). Maximum allowed size is {max_mb} MB."
            )


class AdminImagePreviewWidget(AdminFileWidget):
    """
    Reusable Django Admin ImageField widget that renders:
      - A crisp thumbnail preview of the currently saved image (with lazy loading),
      - An instant live preview via static/js/admin_image_preview.js when a new
        file is picked before clicking Save (runs purely in browser memory),
      - An instant client-side warning if the selected file exceeds ADMIN_IMAGE_MAX_MB.
    """

    class Media:
        js = ("js/admin_image_preview.js",)

    def __init__(self, attrs=None, max_mb=ADMIN_IMAGE_MAX_MB):
        self.max_mb = max_mb
        final_attrs = {"accept": "image/jpeg,image/png,image/webp,image/gif"}
        if attrs:
            final_attrs.update(attrs)
        super().__init__(attrs=final_attrs)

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

        warning_html = mark_safe(
            '<div class="pw-img-size-warning" style="display:none;margin-bottom:8px;padding:8px 12px;'
            'background:#fee2e2;color:#991b1b;border:1.5px solid #dc2626;font-size:12px;font-weight:700;'
            'max-width:440px;"></div>'
        )

        return format_html(
            '<div class="pw-img-preview-wrap" data-max-mb="{}">{}{}{}</div>',
            self.max_mb,
            preview_html,
            warning_html,
            file_input_html,
        )


class ValidatedAdminImageField(forms.ImageField):
    """
    Drop-in Admin form_class for ImageFields:
      - Renders AdminImagePreviewWidget
      - Automatically appends the max upload size (8 MB) to help_text
      - Enforces friendly 8 MB & format validation before Cloudinary upload
    """

    def __init__(self, *args, **kwargs):
        kwargs["widget"] = AdminImagePreviewWidget
        base_help = str(kwargs.get("help_text") or "").strip()
        size_note = f"Accepted formats: JPG, PNG, WebP, GIF. Max file size: {ADMIN_IMAGE_MAX_MB} MB."
        if "MB" not in base_help:
            kwargs["help_text"] = f"{base_help} {size_note}".strip() if base_help else size_note
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        cleaned = super().clean(data, initial)
        if cleaned and isinstance(cleaned, UploadedFile):
            validate_admin_image_upload(cleaned)
        return cleaned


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
