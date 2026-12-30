from django.contrib import admin, messages
from django.db import models
from django.urls import reverse
from django.http import HttpResponseRedirect
from django.utils.html import format_html
from core.utils import send_blog_post_notification
from core.widgets import ValidatedAdminImageField
from .models import (
    BlogPost, BlogSection, Event,
    WebsiteContent, WebsiteMenus,
    EventCoach, EventSponsor, EventPartner, EventPhoto,
    PageContent, WebsiteMenuItem, FooterConfig,
    validate_event_photo,
)


# ─────────────────────────────────────────────
#  BLOG
# ─────────────────────────────────────────────

class BlogSectionInline(admin.StackedInline):
    model = BlogSection
    extra = 1
    fields = ("order", "heading", "body", "image", "code_block", "language")
    ordering = ("order",)
    formfield_overrides = {
        models.ImageField: {"form_class": ValidatedAdminImageField},
    }


@admin.register(BlogPost)
class BlogPostAdmin(admin.ModelAdmin):
    list_display  = ["title", "author", "published", "subscribers_notified", "published_at"]
    list_editable = ["published"]
    prepopulated_fields = {"slug": ("title",)}
    list_filter  = ["published", "notify_subscribers"]
    search_fields = ["title", "author"]
    readonly_fields = ["newsletter_notified_at"]
    actions = ["send_test_preview_to_self", "send_blog_alert_to_subscribers"]
    inlines = [BlogSectionInline]
    formfield_overrides = {
        models.ImageField: {"form_class": ValidatedAdminImageField},
    }

    fieldsets = (
        ("Post info", {
            "fields": ("title", "slug", "author", "published", "published_at")
        }),
        ("Newsletter Email Alert", {
            "fields": ("notify_subscribers", "newsletter_notified_at"),
            "description": (
                "Active newsletter subscribers are automatically emailed once when this post is published. "
                "Drafts are never emailed, and editing an already-published post later will not send duplicate emails."
            ),
        }),
        ("Cover image", {
            "fields": ("cover_image",),
            "classes": ("collapse",),
        }),
        ("Excerpt", {
            "fields": ("excerpt",),
            "description": (
                "Short summary shown on the blog card and used as the preview paragraph in subscriber alert emails "
                "(if left blank, the opening paragraph of the post is used automatically)."
            ),
        }),
    )

    @admin.display(description="Subscribers Emailed", ordering="newsletter_notified_at")
    def subscribers_notified(self, obj):
        if obj.newsletter_notified_at:
            dt_str = obj.newsletter_notified_at.strftime("%b %d, %Y")
            return format_html(
                '<span style="display:inline-block;padding:2px 8px;font-size:11px;font-weight:700;'
                'background:#dcfce7;color:#166534;border:1px solid #86efac;">Sent ({})</span>',
                dt_str,
            )
        if not obj.published:
            return format_html(
                '<span style="color:#64748b;font-size:11px;">Draft</span>'
            )
        if not obj.notify_subscribers:
            return format_html(
                '<span style="color:#64748b;font-size:11px;">Skipped</span>'
            )
        return format_html(
            '<span style="display:inline-block;padding:2px 8px;font-size:11px;font-weight:700;'
            'background:#fef3c7;color:#92400e;border:1px solid #fcd34d;">Not sent yet</span>'
        )

    def has_module_permission(self, request):
        return bool(request.user and request.user.is_superuser)

    def has_view_permission(self, request, obj=None):
        return bool(request.user and request.user.is_superuser)

    def has_add_permission(self, request):
        return bool(request.user and request.user.is_superuser)

    def has_change_permission(self, request, obj=None):
        return bool(request.user and request.user.is_superuser)

    def has_delete_permission(self, request, obj=None):
        return bool(request.user and request.user.is_superuser)

    def save_model(self, request, obj, form, change):
        if not obj.created_by:
            obj.created_by = request.user
        if not obj.author:
            obj.author = request.user.get_full_name() or request.user.username
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        obj = form.instance
        if obj.published and obj.notify_subscribers and not obj.newsletter_notified_at:
            count = send_blog_post_notification(obj, request=request)
            if count > 0:
                self.message_user(
                    request,
                    f"Blog post '{obj.title}' published and queued to notify {count} active newsletter subscriber(s).",
                    level=messages.SUCCESS,
                )
            else:
                self.message_user(
                    request,
                    f"Blog post '{obj.title}' was published. No active newsletter subscribers found to notify.",
                    level=messages.INFO,
                )

    @admin.action(description="Send test preview email to myself")
    def send_test_preview_to_self(self, request, queryset):
        admin_email = (getattr(request.user, "email", "") or "").strip()
        if not admin_email:
            self.message_user(
                request,
                "Your admin account does not have an email address set. Add one under Users first.",
                level=messages.ERROR,
            )
            return

        sent = 0
        errors = []
        for post in queryset[:5]:
            try:
                if send_blog_post_notification(post, request=request, recipient_override=admin_email):
                    sent += 1
            except Exception as exc:
                errors.append(f"{post.title}: {exc}")

        if sent:
            self.message_user(
                request,
                f"Sent test preview email for {sent} blog post(s) to {admin_email}.",
                level=messages.SUCCESS,
            )
        if errors:
            self.message_user(
                request,
                "Some preview emails failed: " + "; ".join(errors),
                level=messages.ERROR,
            )

    @admin.action(description="Send blog post email alert to active newsletter subscribers")
    def send_blog_alert_to_subscribers(self, request, queryset):
        sent_posts = 0
        last_count = 0
        skipped_drafts = 0
        skipped_already_sent = 0

        for post in queryset:
            if not post.published:
                skipped_drafts += 1
                continue
            if post.newsletter_notified_at:
                skipped_already_sent += 1
                continue
            count = send_blog_post_notification(post, request=request)
            if count > 0:
                sent_posts += 1
                last_count = count

        if sent_posts:
            self.message_user(
                request,
                f"Queued blog post alert for {sent_posts} post(s) to {last_count} active subscriber(s).",
                level=messages.SUCCESS,
            )
        elif not skipped_drafts and not skipped_already_sent:
            self.message_user(
                request,
                "No active newsletter subscribers found to notify.",
                level=messages.WARNING,
            )

        if skipped_drafts:
            self.message_user(
                request,
                f"Skipped {skipped_drafts} unpublished draft post(s). Publish them first before emailing subscribers.",
                level=messages.WARNING,
            )
        if skipped_already_sent:
            self.message_user(
                request,
                f"Skipped {skipped_already_sent} post(s) that were already emailed to subscribers.",
                level=messages.INFO,
            )


# ─────────────────────────────────────────────
#  EVENT INLINES
# ─────────────────────────────────────────────

class EventPhotoInline(admin.TabularInline):
    model = EventPhoto
    extra = 0
    readonly_fields = ("thumbnail_preview",)
    fields = ("thumbnail_preview", "image", "order")
    ordering = ("order", "id")
    verbose_name = "Event Photo"
    verbose_name_plural = "Event Photos"

    @admin.display(description="Preview")
    def thumbnail_preview(self, obj):
        if obj and obj.pk and obj.image:
            return format_html(
                '<img src="{}" alt="Event photo" style="width:84px;height:62px;object-fit:cover;'
                'border:2px solid #16213e;box-shadow:2px 2px 0 #16213e;display:block;" />',
                obj.image.url,
            )
        return "—"

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "order" and field is not None:
            field.help_text = "Leave at 0 to auto-number at the end, or enter 1, 2, 3… to reorder."
        return field


class EventCoachInline(admin.TabularInline):
    model = EventCoach
    extra = 1
    autocomplete_fields = ["coach"]
    fields = ("coach", "role", "order")
    ordering = ("order",)
    verbose_name = "Coach"
    verbose_name_plural = "Coaches"


class EventSponsorInline(admin.TabularInline):
    model = EventSponsor
    extra = 1
    autocomplete_fields = ["sponsor"]
    fields = ("sponsor", "description", "order")
    ordering = ("order",)
    verbose_name = "Sponsor"
    verbose_name_plural = "Sponsors"


class EventPartnerInline(admin.TabularInline):
    model = EventPartner
    extra = 1
    autocomplete_fields = ["partner"]
    fields = ("partner", "description", "order")
    ordering = ("order",)
    verbose_name = "Partner"
    verbose_name_plural = "Partners"

    def _can_manage_event_partners(self, request, obj=None):
        if not request.user.is_authenticated:
            return False
        if request.user.is_superuser:
            return True
        if obj is None:
            return request.user.is_staff
        return bool(
            obj.owner_id == request.user.id
            or obj.co_organizers.filter(pk=request.user.pk).exists()
        )

    def has_view_permission(self, request, obj=None):
        return self._can_manage_event_partners(request, obj)

    def has_add_permission(self, request, obj=None):
        return self._can_manage_event_partners(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._can_manage_event_partners(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self._can_manage_event_partners(request, obj)


from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Max
from django.utils import timezone


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    """Form field supporting multi-file image selection with format & size validation."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault(
            "widget",
            MultipleFileInput(attrs={
                "multiple": True,
                "accept": "image/jpeg,image/png,image/webp",
            }),
        )
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_file_clean = super().clean
        if not data:
            return []
        files = data if isinstance(data, (list, tuple)) else [data]
        cleaned_files = []
        for item in files:
            if not item:
                continue
            cleaned = single_file_clean(item, initial)
            validate_event_photo(cleaned)
            cleaned_files.append(cleaned)
        return cleaned_files


class EventAdminForm(forms.ModelForm):
    bulk_photos = MultipleImageField(
        required=False,
        label="Upload multiple photos at once",
        help_text=(
            "Select one or more JPG, PNG, or WebP photos (max 8 MB each). "
            "They will be added to the Event Photos gallery below when you click Save."
        ),
    )

    class Meta:
        model = Event
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if (
            self.instance
            and self.instance.pk
            and self.instance.start_date
            and self.instance.start_date < timezone.now()
            and "application_open" in self.fields
        ):
            self.initial["application_open"] = False
            self.fields["application_open"].initial = False
            self.fields["application_open"].disabled = True
            self.fields["application_open"].help_text = (
                "Applications are automatically closed because this event's start date has passed."
            )

        effective_workshop_type = (
            self.data.get("workshop_type")
            if (self.is_bound and "workshop_type" in self.data)
            else (getattr(self.instance, "workshop_type", None) or "in_person")
        )
        is_organizer_or_unbound = (not self.is_bound) or ("workshop_type" not in self.data)

        if effective_workshop_type != "remote" and "meeting_url" in self.fields:
            if is_organizer_or_unbound:
                self.fields["meeting_url"].disabled = True
                self.initial["meeting_url"] = ""
                self.fields["meeting_url"].help_text = (
                    "Disabled because this workshop is set to In-Person. "
                    "Enter meeting URL if you chose to host this online."
                )

        if effective_workshop_type == "remote":
            physical_fields = {
                "location": "",
                "venue_name": "",
                "latitude": None,
                "longitude": None,
            }
            if is_organizer_or_unbound:
                for fname, empty_val in physical_fields.items():
                    if fname in self.fields:
                        self.fields[fname].disabled = True
                        self.initial[fname] = empty_val
                        self.fields[fname].help_text = (
                            "Disabled because this workshop is hosted Online / Remote. "
                            "Use Online meeting URL below instead."
                        )

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get("start_date")
        end_date = cleaned_data.get("end_date")
        application_open = cleaned_data.get("application_open")
        title = cleaned_data.get("title")
        published = cleaned_data.get("published")
        slug = cleaned_data.get("slug")

        if start_date and end_date and end_date < start_date:
            raise ValidationError({"end_date": "End date cannot be earlier than start date."})

        workshop_type = cleaned_data.get("workshop_type") or getattr(self.instance, "workshop_type", "in_person")
        meeting_url = (cleaned_data.get("meeting_url") or "").strip()
        if workshop_type != "remote":
            if meeting_url:
                raise ValidationError({
                    "meeting_url": "Meeting URL can only be entered when the workshop is hosted Online / Remote."
                })
            cleaned_data["meeting_url"] = ""
        else:
            field_errors = {}
            if not self.fields["location"].disabled and (cleaned_data.get("location") or "").strip():
                field_errors["location"] = "Physical location cannot be entered for an Online / Remote workshop."
            if not self.fields["venue_name"].disabled and (cleaned_data.get("venue_name") or "").strip():
                field_errors["venue_name"] = "Venue name cannot be entered for an Online / Remote workshop."
            if not self.fields["latitude"].disabled and cleaned_data.get("latitude") is not None:
                field_errors["latitude"] = "Latitude cannot be entered for an Online / Remote workshop."
            if not self.fields["longitude"].disabled and cleaned_data.get("longitude") is not None:
                field_errors["longitude"] = "Longitude cannot be entered for an Online / Remote workshop."
            if field_errors:
                raise ValidationError(field_errors)
            cleaned_data["location"] = ""
            cleaned_data["venue_name"] = ""
            cleaned_data["latitude"] = None
            cleaned_data["longitude"] = None

        if application_open and start_date and start_date < timezone.now():
            if self.instance and self.instance.pk:
                cleaned_data["application_open"] = False
            else:
                raise ValidationError({"application_open": "The start date has already passed. Applications cannot be open for a past event."})

        if not published and title:
            from django.utils.text import slugify
            expected_base = slugify(title)
            if expected_base and (not slug or not slug.startswith(expected_base)):
                base_slug = expected_base
                new_slug = base_slug
                cnt = 1
                qs = Event.objects.exclude(pk=self.instance.pk) if (self.instance and self.instance.pk) else Event.objects.all()
                while qs.filter(slug=new_slug).exists():
                    new_slug = f"{base_slug}-{cnt}"
                    cnt += 1
                cleaned_data["slug"] = new_slug

        return cleaned_data


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    form = EventAdminForm
    formfield_overrides = {
        models.ImageField: {"form_class": ValidatedAdminImageField},
    }
    list_display  = ["title", "workshop_type", "start_date", "city", "country", "expected_attendees", "application_open", "published"]
    list_editable = ["published", "application_open"]
    prepopulated_fields = {"slug": ("title",)}
    list_filter  = ["published", "application_open", "workshop_type", "country"]
    search_fields = ["title", "city", "location", "country"]
    inlines = [EventPhotoInline, EventCoachInline, EventSponsorInline, EventPartnerInline]

    class Media:
        js = ("js/admin_event_fields.js",)

    filter_horizontal = ("co_organizers",)

    fieldsets = (
        ("Core", {
            "fields": ("title", "slug", "tagline", "image", "published", "owner", "co_organizers")
        }),
        ("Dates & Location", {
            "fields": ("workshop_type", "start_date", "end_date", "location", "venue_name", "meeting_url", "city", "country")
        }),
        ("Map Coordinates", {
            "fields": ("latitude", "longitude"),
            "classes": ("collapse",),
            "description": "Optional — used on the event map page."
        }),
        ("About", {
            "fields": ("description",)
        }),
        ("Schedule", {
            "fields": (
                "day1_title", "day1_schedule",
                "day2_title", "day2_schedule",
                "day3_title", "day3_schedule",
            )
        }),
        ("What Attendees Learn & Who Should Apply", {
            "fields": ("what_you_learn", "who_should_apply")
        }),
        ("FAQ", {
            "fields": ("faq",)
        }),
        ("Applications", {
            "fields": ("application_open", "application_deadline")
        }),
        ("Attendance & Capacity", {
            "fields": ("expected_attendees",),
            "description": "Target number of attendees planned for this event."
        }),
        ("Customization", {
            "fields": ("custom_html", "sponsors_title", "schedule_title")
        }),
        ("Event Photo Gallery (Bulk Upload)", {
            "fields": ("bulk_photos",),
            "description": (
                "Upload workshop photos to showcase on the event page. "
                "1–4 photos appear as upright cards; 5 or more photos appear in a tilted marquee."
            ),
        }),
    )

    def has_add_permission(self, request):
        if not request.user.is_superuser:
            return False
        return super().has_add_permission(request)

    @admin.display(description="Event page preview")
    def preview_link(self, obj):
        if not obj or not obj.pk:
            return "—"
        return format_html(
            '<a href="{}" target="_blank" rel="noopener" '
            'style="display:inline-flex;align-items:center;gap:6px;padding:7px 14px;'
            'background:#16213E;color:#FFD43B;border:2px solid #16213E;border-radius:6px;'
            'font-weight:700;font-size:13px;text-decoration:none;">'
            '&#128065; Preview event page &#8599;</a>'
            '<span style="margin-left:10px;color:#64748b;font-size:12px;">'
            'Opens in a new tab (shows saved changes only).</span>',
            obj.get_preview_url(),
        )

    def get_list_display(self, request):
        base = list(super().get_list_display(request))

        def preview_column(obj):
            if obj and obj.pk and obj.can_preview(request.user):
                return format_html(
                    '<a href="{}" target="_blank" rel="noopener" '
                    'style="display:inline-block;padding:3px 9px;background:#16213E;color:#FFD43B;'
                    'border-radius:4px;font-weight:700;font-size:11px;text-decoration:none;white-space:nowrap;">'
                    'Preview &#8599;</a>',
                    obj.get_preview_url(),
                )
            return "—"

        preview_column.short_description = "Preview"
        return base + [preview_column]

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if obj and obj.pk and obj.can_preview(request.user):
            ro.append("preview_link")
        if not request.user.is_superuser:
            ro.extend(["owner", "workshop_type"])
        return ro

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)
        show_preview = bool(obj and obj.pk and obj.can_preview(request.user))
        filtered = []
        for title, opts in fieldsets:
            fields = tuple(opts.get("fields", ()))
            if not request.user.is_superuser:
                fields = tuple(f for f in fields if f != "co_organizers")
            if title == "Core" and show_preview:
                fields = ("preview_link",) + fields
            new_opts = {**opts, "fields": fields}
            filtered.append((title, new_opts))
        return tuple(filtered)

    def change_view(self, request, object_id, form_url="", extra_context=None):
        extra_context = extra_context or {}
        obj = self.get_object(request, object_id)
        if obj and obj.can_preview(request.user):
            extra_context["can_preview_event"] = True
            extra_context["preview_url"] = obj.get_preview_url()
        else:
            extra_context["can_preview_event"] = False
        return super().change_view(request, object_id, form_url=form_url, extra_context=extra_context)

    def response_change(self, request, obj):
        if "_save_and_preview" in request.POST and obj.can_preview(request.user):
            self.message_user(
                request,
                f"Saved '{obj.title}'. Opening event preview.",
                level=messages.SUCCESS,
            )
            return HttpResponseRedirect(obj.get_preview_url())
        return super().response_change(request, obj)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        from django.db.models import Q
        return qs.filter(Q(owner=request.user) | Q(co_organizers=request.user)).distinct()

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "co_organizers":
            from django.contrib.auth import get_user_model
            User = get_user_model()
            # Only show active organizers, excluding superusers and system accounts (admin, render)
            qs = User.objects.filter(is_active=True).exclude(is_superuser=True).exclude(username__in=["admin", "render"])
            object_id = request.resolver_match.kwargs.get("object_id") if request.resolver_match else None
            if object_id:
                try:
                    obj = self.get_object(request, object_id)
                    if obj and obj.owner_id:
                        qs = qs.exclude(id=obj.owner_id)
                except Exception:
                    pass
            elif not request.user.is_superuser:
                qs = qs.exclude(id=request.user.id)
            kwargs["queryset"] = qs.order_by("username")
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        if not request.user.is_superuser and not obj.owner:
            obj.owner = request.user
        super().save_model(request, obj, form, change)

    def save_formset(self, request, form, formset, change):
        instances = formset.save(commit=False)
        for obj in formset.deleted_objects:
            obj.delete()

        next_photo_order = None
        if formset.model is EventPhoto:
            current_max = form.instance.photos.aggregate(max_order=Max("order"))["max_order"]
            next_photo_order = (current_max + 1) if current_max is not None else 1

        for inst in instances:
            if isinstance(inst, EventPhoto):
                if not inst.uploaded_by_id:
                    inst.uploaded_by = request.user
                if inst.pk is None and inst.order == 0:
                    inst.order = next_photo_order
                    next_photo_order += 1
            inst.save()
        formset.save_m2m()

    def save_related(self, request, form, formsets, change):
        old_co_organizer_ids = set(form.instance.co_organizers.values_list("id", flat=True)) if change else set()
        super().save_related(request, form, formsets, change)

        bulk_files = form.cleaned_data.get("bulk_photos") or []
        if bulk_files and (request.user.is_superuser or request.user.has_perm("content.add_eventphoto")):
            current_max = form.instance.photos.aggregate(max_order=Max("order"))["max_order"]
            next_order = (current_max + 1) if current_max is not None else 1
            for idx, uploaded_img in enumerate(bulk_files):
                EventPhoto.objects.create(
                    event=form.instance,
                    image=uploaded_img,
                    order=next_order + idx,
                    uploaded_by=request.user,
                )
            self.message_user(
                request,
                f"Uploaded {len(bulk_files)} photo(s) to {form.instance.title}.",
            )

        if change:
            new_co_organizer_ids = set(form.instance.co_organizers.values_list("id", flat=True))
            removed_ids = old_co_organizer_ids - new_co_organizer_ids
            if removed_ids:
                from django.contrib.auth import get_user_model
                from .utils import send_co_organizer_removal_notification
                User = get_user_model()
                for removed_user in User.objects.filter(id__in=removed_ids):
                    send_co_organizer_removal_notification(removed_user, form.instance)


# ─────────────────────────────────────────────
#  WEBSITE CONTENT — per-page admin base class
# ─────────────────────────────────────────────

class PageContentAdmin(admin.ModelAdmin):
    """
    Admin for website content.
    If no 'page' filter is active, it renders a custom template showing buttons for each page.
    If a 'page' filter is active, it shows the list of fields for that page.
    """
    list_display  = ["label", "value_preview", "content_type_badge", "updated_at"]
    search_fields = ["label", "value"]
    ordering      = ["key"]
    readonly_fields = ["key", "label", "content_type", "hint_display"]
    list_filter   = ["page"]
    formfield_overrides = {
        models.ImageField: {"form_class": ValidatedAdminImageField},
    }

    def get_fieldsets(self, request, obj=None):
        base_info = (None, {
            "fields": ("label", "key", "content_type"),
            "description": (
                "<strong>Note:</strong> Label, Key, and Type are set automatically. "
                "Edit the content below."
            ),
        })
        if obj and obj.content_type == "image":
            return (
                base_info,
                ("Hero / Banner Image", {
                    "fields": ("hint_display", "image"),
                }),
            )
        return (
            base_info,
            ("✏️ Edit Content", {
                "fields": ("hint_display", "value"),
            }),
        )

    def changelist_view(self, request, extra_context=None):
        if not request.GET.get('page__exact'):
            # Show the category grid if no page is selected
            from django.template.response import TemplateResponse
            from .models import PageContent
            pages = []
            for slug, name in PageContent.PAGE_CHOICES:
                pages.append({"slug": slug, "name": name})
            
            context = {
                **self.admin_site.each_context(request),
                "title": "Select a Website Page to Edit",
                "pages": pages,
                "opts": self.model._meta,
            }
            return TemplateResponse(request, "admin/content/pagecontent/page_grid.html", context)
        
        return super().changelist_view(request, extra_context)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        from django.core.cache import cache
        cache.delete("site_page_content_map")

    # ── Display helpers ──────────────────────────────────────────────────────

    def image_preview(self, obj):
        if obj and obj.image:
            return format_html(
                '<img src="{}" alt="{}" style="max-height:180px;max-width:360px;object-fit:cover;border:2px solid #16213e;box-shadow:3px 3px 0 #16213e;" />',
                obj.image.url,
                obj.label,
            )
        return format_html(
            '<span style="color:#64748b;font-style:italic;">No custom image uploaded — default template image is currently displayed.</span>'
        )
    image_preview.short_description = "Current Preview"

    def hint_display(self, obj):
        if obj.admin_help_text:
            return format_html(
                '<div style="background:#fffbec;border-left:4px solid #f0ad00;'
                'padding:0.75rem 1rem;border-radius:0 0.375rem 0.375rem 0;'
                'font-size:0.9rem;color:#4a4a4a;max-width:700px;">'
                '💡 <strong>What to write:</strong> {}'
                '</div>',
                obj.admin_help_text,
            )
        return "—"
    hint_display.short_description = "Guidance"

    def value_preview(self, obj):
        if obj.content_type == "image":
            if obj.image:
                return format_html(
                    '<span style="display:inline-flex;align-items:center;gap:8px;">'
                    '<img src="{}" alt="" style="height:32px;width:56px;object-fit:cover;border:1.5px solid #16213e;" />'
                    '<span style="color:#15803d;font-weight:700;">Custom image uploaded</span></span>',
                    obj.image.url,
                )
            return format_html(
                '<span style="color:#94a3b8;font-style:italic;">Default template image (click to upload)</span>'
            )
        if obj.value:
            preview = obj.value[:90] + ("…" if len(obj.value) > 90 else "")
            return format_html('<span style="color:#333;">{}</span>', preview)
        return format_html(
            '<span style="color:#bbb;font-style:italic;">Not set — template default will show</span>'
        )
    value_preview.short_description = "Current Value (click to edit)"

    def content_type_badge(self, obj):
        colour_map = {"text": "#4B8BBE", "richtext": "#306998", "image": "#16213E"}
        colour = colour_map.get(obj.content_type, "#306998")
        return format_html(
            '<span style="background:{};color:#fff;padding:2px 8px;'
            'border-radius:12px;font-size:0.78rem;">{}</span>',
            colour, obj.get_content_type_display(),
        )
    content_type_badge.short_description = "Type"

admin.site.register(PageContent, PageContentAdmin)



# ─────────────────────────────────────────────
#  WEBSITE MENUS
#  Single admin entry — shows ALL header + footer items together
# ─────────────────────────────────────────────

class ChildMenuItemInline(admin.TabularInline):
    model = WebsiteMenuItem
    fk_name = "parent"
    extra = 1
    fields = ("label", "url", "order", "open_in_new_tab", "is_active")
    ordering = ("order",)
    verbose_name = "Dropdown child link"
    verbose_name_plural = "Dropdown child links (shown under this item)"

    def get_queryset(self, request):
        return super().get_queryset(request)


@admin.register(WebsiteMenuItem)
class WebsiteMenuItemAdmin(admin.ModelAdmin):
    list_display  = [
        "indented_label", "position_badge", "parent_or_column", "url",
        "order", "is_active",
    ]
    list_editable = ["order", "is_active"]
    list_filter   = ["position", "is_active", "footer_column"]
    search_fields = ["label", "url", "footer_column", "parent__label"]
    ordering      = ["position", "footer_column", "order", "label"]
    inlines       = [ChildMenuItemInline]

    fieldsets = (
        ("Link details", {
            "fields": ("label", "url", "open_in_new_tab"),
            "description": (
                "Set the text shown in the navigation and the URL it links to."
            ),
        }),
        ("Where does this appear?", {
            "fields": ("position", "parent"),
            "description": (
                "<strong>Header items:</strong> leave Parent blank for top-level links "
                "(they appear in the main nav bar). Set Parent to make this a dropdown child "
                "under another header item.<br>"
                "<strong>Footer items:</strong> leave Parent blank. Set Footer Column "
                "to group this link into a labelled column."
            ),
        }),
        ("Footer column (footer items only)", {
            "fields": ("footer_column",),
            "description": (
                "Type the column heading this footer link belongs to, "
                "e.g. <em>Python Weekend</em>, <em>Support Us</em>, <em>Resources</em>, <em>Legal</em>."
            ),
        }),
        ("Display order", {
            "fields": ("order", "is_active"),
        }),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("parent")

    def indented_label(self, obj):
        if obj.parent_id:
            return format_html(
                '<span style="margin-left:1.5rem;color:#6c757d;">↳ {}</span>',
                obj.label,
            )
        return format_html('<strong>{}</strong>', obj.label)
    indented_label.short_description = "Label"
    indented_label.admin_order_field = "label"

    def position_badge(self, obj):
        colour = "#4B8BBE" if obj.position == "header" else "#16213E"
        return format_html(
            '<span style="background:{};color:#fff;padding:2px 10px;'
            'border-radius:12px;font-size:0.78rem;font-weight:600;">{}</span>',
            colour, obj.get_position_display(),
        )
    position_badge.short_description = "Position"
    position_badge.admin_order_field = "position"

    def parent_or_column(self, obj):
        if obj.position == "header":
            return obj.parent.label if obj.parent else "Top-level nav"
        return obj.footer_column or "—"
    parent_or_column.short_description = "Group / Column"

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        from .models import FooterConfig
        cfg, _ = FooterConfig.objects.get_or_create(pk=1)
        extra_context['footer_config_url'] = reverse("admin:content_footerconfig_change", args=[cfg.pk])
        return super().changelist_view(request, extra_context=extra_context)

    def _clear_menu_cache(self):
        from django.core.cache import cache
        cache.delete("site_menu_header")
        cache.delete("site_menu_footer")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        self._clear_menu_cache()

    def save_formset(self, request, form, formset, change):
        super().save_formset(request, form, formset, change)
        self._clear_menu_cache()

    def delete_model(self, request, obj):
        super().delete_model(request, obj)
        self._clear_menu_cache()

    def delete_queryset(self, request, queryset):
        super().delete_queryset(request, queryset)
        self._clear_menu_cache()


# ─────────────────────────────────────────────
#  FOOTER CONFIG  (social links, tagline, copyright)
# ─────────────────────────────────────────────

@admin.register(FooterConfig)
class FooterConfigAdmin(admin.ModelAdmin):
    fieldsets = (
        ("Brand Tagline & Copyright", {
            "fields": ("tagline", "copyright_text"),
            "description": (
                "The copyright text appears as a single line at the bottom of every page. "
                "Use {year} as a dynamic year placeholder. "
                "In the template's static fallback, \"Code Campus International\" is automatically rendered as a link to codecampus.com.ng."
            ),
        }),
        ("Social Media Links", {
            "fields": ("facebook_url", "instagram_url", "twitter_url", "linkedin_url"),
            "description": "Leave any field blank to hide that social icon in the footer.",
        }),
    )

    def get_model_perms(self, request):
        return {}  # Hide from admin index (accessed via WebsiteMenuItemAdmin)

    def has_add_permission(self, request):
        return not FooterConfig.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        cfg, _ = FooterConfig.objects.get_or_create(pk=1)
        return HttpResponseRedirect(
            reverse("admin:content_footerconfig_change", args=[cfg.pk])
        )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        from django.core.cache import cache
        cache.delete("site_footer_config")


# ─────────────────────────────────────────────
#  LEGACY MODELS — hidden from sidebar
# ─────────────────────────────────────────────

# ─────────────────────────────────────────────
#  LEGACY STUBS
#  (These models are kept to avoid migration conflicts, but are intentionally hidden from the admin)
# ─────────────────────────────────────────────
