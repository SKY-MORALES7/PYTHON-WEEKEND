from django import forms
from django.contrib import admin
from django.db import models
from core.widgets import ValidatedAdminImageField
from .models import Form, Question, Answer, OrganizerApplication, EventApplication, PortalNotification
from content.models import Event


from django.utils import timezone
from django.utils.html import format_html
from django.utils.safestring import mark_safe


class EventApplicationChangelistForm(forms.ModelForm):
    class Meta:
        model = EventApplication
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            if self.instance.status in ("approved", "rejected"):
                if "status" in self.fields:
                    self.fields["status"].disabled = True


@admin.register(EventApplication)
class EventApplicationAdmin(admin.ModelAdmin):
    form = EventApplicationChangelistForm
    change_list_template = "admin/applications/eventapplication/change_list.html"
    list_display = ("full_name", "email", "event", "status", "created_at")
    list_filter = ("status", "event", "created_at")
    list_editable = ("status",)
    search_fields = ("full_name", "email", "event__title")
    readonly_fields = ("created_at", "submitted_answers_display")

    fieldsets = (
        ("Applicant Information", {
            "fields": ("full_name", "email", "event", "created_at"),
        }),
        ("Submitted Questions & Answers", {
            "fields": ("submitted_answers_display",),
            "description": "The exact questions and responses provided by the applicant when filling out this event's application form.",
        }),
        ("Review & Approval", {
            "fields": ("status",),
        }),
    )

    def get_changelist_form(self, request, **kwargs):
        return EventApplicationChangelistForm

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if obj and obj.status in ("approved", "rejected"):
            if "status" not in ro:
                ro.append("status")
        return ro

    @admin.display(description="Submitted Responses")
    def submitted_answers_display(self, obj):
        if not obj.pk:
            return "Save this application to view responses."

        # Fetch answers linked directly to this application, or fallback to email/form match
        answers = list(obj.answers.select_related("question").all())
        if not answers and obj.form:
            answers = list(Answer.objects.filter(question__form=obj.form, applicant_email=obj.email).select_related("question"))

        if not answers:
            return format_html("<p style='color: #64748b; font-style: italic;'>No answers recorded for this applicant.</p>")

        html_blocks = ["<div style='display: flex; flex-direction: column; gap: 0.85rem; max-width: 760px; margin-top: 0.5rem;'>"]
        for ans in answers:
            q_title = ans.question.title
            q_val = ans.answer.strip() if ans.answer else "(No answer provided)"
            html_blocks.append(
                format_html(
                    """
                    <div style="background: #f8fafc; border: 1.5px solid #cbd5e1; border-left: 4px solid #306998; padding: 0.85rem 1.15rem; border-radius: 4px;">
                        <div style="font-weight: 700; color: #16213e; font-size: 0.95rem; margin-bottom: 0.35rem;">{}</div>
                        <div style="color: #334155; font-size: 0.95rem; white-space: pre-wrap; line-height: 1.55;">{}</div>
                    </div>
                    """,
                    q_title,
                    q_val
                )
            )
        html_blocks.append("</div>")
        return mark_safe("".join(html_blocks))

    actions = ["approve_applications", "reject_applications", "resend_approval_email"]

    def save_model(self, request, obj, form, change):
        obj._portal_login_url = request.build_absolute_uri("/portal/login/")
        super().save_model(request, obj, form, change)

    @admin.action(description="Approve selected attendee applications (pending only)")
    def approve_applications(self, request, queryset):
        pending_qs = queryset.filter(status="pending")
        portal_login_url = request.build_absolute_uri("/portal/login/")
        count = 0
        for app in pending_qs:
            app._portal_login_url = portal_login_url
            app.status = "approved"
            app.save()
            count += 1
        skipped = queryset.count() - count
        if skipped > 0:
            self.message_user(
                request,
                f"{count} pending application(s) approved and notification emails sent. "
                f"{skipped} application(s) were already finalized (approved/rejected) and remained unchanged."
            )
        else:
            self.message_user(request, f"{count} application(s) approved and notification emails sent.")

    @admin.action(description="Reject selected attendee applications (pending only)")
    def reject_applications(self, request, queryset):
        pending_qs = queryset.filter(status="pending")
        count = 0
        for app in pending_qs:
            app.status = "rejected"
            app.save()
            count += 1
        skipped = queryset.count() - count
        if skipped > 0:
            self.message_user(
                request,
                f"{count} pending application(s) rejected and notification emails sent. "
                f"{skipped} application(s) were already finalized (approved/rejected) and remained unchanged."
            )
        else:
            self.message_user(request, f"{count} application(s) rejected and notification emails sent.")

    @admin.action(description="Resend approval & portal login email (approved only)")
    def resend_approval_email(self, request, queryset):
        from django.contrib import messages as django_messages
        approved_qs = queryset.filter(status="approved")
        portal_login_url = request.build_absolute_uri("/portal/login/")
        sent = 0
        errors = []
        for app in approved_qs:
            app._portal_login_url = portal_login_url
            try:
                app.send_status_email(sync=True)
                sent += 1
            except Exception as exc:
                errors.append(f"{app.email}: {exc}")

        if sent:
            self.message_user(
                request,
                f"Approval & portal email delivered via Resend to {sent} approved participant(s).",
                level=django_messages.SUCCESS,
            )
        if errors:
            self.message_user(
                request,
                "Email delivery failed — " + "; ".join(errors),
                level=django_messages.ERROR,
            )
        if not sent and not errors:
            self.message_user(
                request,
                "No approved applications were selected.",
                level=django_messages.WARNING,
            )

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "event" and not request.user.is_superuser:
            from django.db.models import Q
            kwargs["queryset"] = Event.objects.filter(
                Q(owner=request.user) | Q(co_organizers=request.user)
            ).distinct()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_field_queryset(self, db, db_field, request):
        if db_field.name == "event" and not request.user.is_superuser:
            from django.db.models import Q
            return Event.objects.filter(
                Q(owner=request.user) | Q(co_organizers=request.user)
            ).distinct()
        return super().get_field_queryset(db, db_field, request)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        from django.db.models import Q
        return qs.filter(Q(event__owner=request.user) | Q(event__co_organizers=request.user)).distinct()

    def has_add_permission(self, request):
        # Event applications must always originate from frontend attendee submissions
        return False

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        from django.db.models import Q

        base_qs = self.get_queryset(request)

        # Single event drilled down mode
        event_id = request.GET.get("event__id__exact") or request.GET.get("event__id")
        current_event = None
        if event_id:
            try:
                current_event = Event.objects.get(pk=int(event_id))
            except (Event.DoesNotExist, ValueError):
                pass

        extra_context["current_event"] = current_event

        now = timezone.now()

        if current_event:
            ev_apps = base_qs.filter(event=current_event)
            extra_context["current_event_total"] = ev_apps.count()
            extra_context["current_event_approved"] = ev_apps.filter(status="approved").count()
            extra_context["current_event_pending"] = ev_apps.filter(status="pending").count()
            extra_context["current_event_rejected"] = ev_apps.filter(status="rejected").count()
            extra_context["is_grouped_view"] = False

            if current_event.end_date:
                cur_is_passed = current_event.end_date < now
            elif current_event.start_date:
                cur_is_passed = current_event.start_date < now
            else:
                cur_is_passed = False
            extra_context["current_event_is_passed"] = cur_is_passed

            # Organizer lookup for drilled-down event
            cur_org_app = None
            if current_event.owner and current_event.owner.email:
                cur_org_app = OrganizerApplication.objects.filter(lead_email__iexact=current_event.owner.email).order_by("-submitted_at").first()
            if not cur_org_app and hasattr(current_event, 'returning_organizers'):
                cur_org_app = current_event.returning_organizers.order_by("-submitted_at").first()
            if cur_org_app:
                extra_context["current_event_organizer_name"] = f"{cur_org_app.lead_first_name} {cur_org_app.lead_last_name}".strip()
                extra_context["current_event_organizer_app_id"] = cur_org_app.id
            elif current_event.owner:
                extra_context["current_event_organizer_name"] = f"{current_event.owner.first_name} {current_event.owner.last_name}".strip() or current_event.owner.username
                extra_context["current_event_organizer_app_id"] = None
            else:
                extra_context["current_event_organizer_name"] = "Platform Admin"
                extra_context["current_event_organizer_app_id"] = None
        else:
            # Grouped view overview for all accessible events (ordered by newest first)
            if request.user.is_superuser:
                accessible_events = Event.objects.all().order_by("-id")
            else:
                accessible_events = Event.objects.filter(
                    Q(owner=request.user) | Q(co_organizers=request.user)
                ).distinct().order_by("-id")

            grouped_data = []
            for ev in accessible_events:
                ev_apps = base_qs.filter(event=ev)
                tot = ev_apps.count()
                appr = ev_apps.filter(status="approved").count()
                pend = ev_apps.filter(status="pending").count()
                rej = ev_apps.filter(status="rejected").count()
                expected = getattr(ev, "expected_attendees", 50) or 50
                pct = min(100, int((tot / expected) * 100)) if expected > 0 else 0

                if ev.end_date:
                    ev_passed = ev.end_date < now
                elif ev.start_date:
                    ev_passed = ev.start_date < now
                else:
                    ev_passed = False

                # Organizer lookup for admin view
                organizer_name = None
                organizer_app_id = None
                org_app = None

                if ev.owner:
                    if ev.owner.email:
                        org_app = OrganizerApplication.objects.filter(lead_email__iexact=ev.owner.email).order_by("-submitted_at").first()
                    if not org_app and (ev.owner.first_name or ev.owner.last_name):
                        org_app = OrganizerApplication.objects.filter(
                            Q(lead_first_name__iexact=ev.owner.first_name, lead_last_name__iexact=ev.owner.last_name) |
                            Q(lead_first_name__iexact=ev.owner.first_name)
                        ).order_by("-submitted_at").first()

                if not org_app and hasattr(ev, 'returning_organizers'):
                    org_app = ev.returning_organizers.order_by("-submitted_at").first()

                if not org_app and ev.co_organizers.exists():
                    co_emails = list(ev.co_organizers.values_list('email', flat=True))
                    org_app = OrganizerApplication.objects.filter(lead_email__in=co_emails).order_by("-submitted_at").first()

                if not org_app:
                    # Match by target state or country in event title or city
                    for cand in OrganizerApplication.objects.all():
                        if cand.target_state and (cand.target_state.lower() in ev.title.lower() or (ev.city and cand.target_state.lower() in ev.city.lower())):
                            org_app = cand
                            break

                if org_app:
                    organizer_name = f"{org_app.lead_first_name} {org_app.lead_last_name}".strip()
                    organizer_app_id = org_app.id
                elif ev.owner:
                    organizer_name = f"{ev.owner.first_name} {ev.owner.last_name}".strip() or ev.owner.username
                else:
                    organizer_name = "Platform Admin"

                grouped_data.append({
                    "event": ev,
                    "expected_attendees": expected,
                    "total_applicants": tot,
                    "approved_count": appr,
                    "pending_count": pend,
                    "rejected_count": rej,
                    "progress_pct": pct,
                    "applications": list(ev_apps[:2]),
                    "has_more": tot > 2,
                    "organizer_name": organizer_name,
                    "organizer_app_id": organizer_app_id,
                    "is_passed": ev_passed,
                })

            unassigned_apps = base_qs.filter(event__isnull=True)
            if unassigned_apps.exists():
                u_tot = unassigned_apps.count()
                grouped_data.append({
                    "event": None,
                    "expected_attendees": "N/A",
                    "total_applicants": u_tot,
                    "approved_count": unassigned_apps.filter(status="approved").count(),
                    "pending_count": unassigned_apps.filter(status="pending").count(),
                    "rejected_count": unassigned_apps.filter(status="rejected").count(),
                    "progress_pct": 0,
                    "applications": list(unassigned_apps[:2]),
                    "has_more": u_tot > 2,
                })

            extra_context["grouped_events"] = grouped_data
            extra_context["is_grouped_view"] = bool(request.GET.get("view") != "flat" and not request.GET.get("q"))
            extra_context["is_super_admin"] = bool(request.user and request.user.is_superuser)

        return super().changelist_view(request, extra_context=extra_context)


# ─────────────────────────────────────────────
#  QUESTION INLINE (inside Form)
# ─────────────────────────────────────────────

class QuestionInlineForm(forms.ModelForm):
    class Meta:
        model = Question
        fields = ("title", "help_text", "question_type", "choices", "is_required")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.is_builtin:
            for fname in ("title", "help_text", "question_type", "choices", "is_required"):
                if fname in self.fields:
                    self.fields[fname].disabled = True
            if "title" in self.fields:
                if self.instance.is_builtin_first_name:
                    slot = "#1 (Always 1st)"
                elif self.instance.is_builtin_last_name:
                    slot = "#2 (Always 2nd)"
                elif self.instance.is_builtin_other_names:
                    slot = "#3 (Always 3rd — Optional)"
                else:
                    slot = "#4 (Always 4th)"
                self.fields["title"].help_text = (
                    f"Built-in field {slot}. Its position and settings cannot be changed."
                )


class QuestionInlineFormSet(forms.BaseInlineFormSet):
    def add_fields(self, form, index):
        super().add_fields(form, index)
        if form.instance and form.instance.pk and form.instance.is_builtin and "DELETE" in form.fields:
            form.fields["DELETE"].disabled = True

    def clean(self):
        super().clean()
        for form in self.forms:
            if not hasattr(form, "cleaned_data") or not form.cleaned_data:
                continue
            if form.instance and form.instance.pk and form.instance.is_builtin and form.cleaned_data.get("DELETE"):
                raise forms.ValidationError(
                    "First Name (#1), Last Name (#2), Other Names (#3), and Email Address (#4) are built-in fields and cannot be deleted."
                )


class QuestionInline(admin.StackedInline):
    model = Question
    form = QuestionInlineForm
    formset = QuestionInlineFormSet
    extra = 1
    verbose_name = "Question"
    verbose_name_plural = (
        "Questions — 'First Name' (#1), 'Last Name' (#2), 'Other Names' (#3, optional), and 'Email Address' (#4) are built-in fields. "
        "Default workshop questions (#5+) are pre-filled on new forms and can be edited, deleted, or extended."
    )
    fields = ("title", "help_text", "question_type", "choices", "is_required")
    ordering = ("order", "id")
    formfield_overrides = {
        models.TextField: {'widget': admin.widgets.AdminTextareaWidget(attrs={'rows': 3, 'cols': 60})},
        models.CharField: {'widget': admin.widgets.AdminTextInputWidget(attrs={'size': 60})},
    }
    class Media:
        js = ("js/admin_question_fields.js",)


# ─────────────────────────────────────────────
#  FORM
# ─────────────────────────────────────────────

@admin.register(Form)
class FormAdmin(admin.ModelAdmin):
    list_display = ("event", "text_header", "is_open", "created_at")
    list_filter = ("is_open",)
    search_fields = ("event__title", "text_header")
    inlines = [QuestionInline]
    formfield_overrides = {
        models.ImageField: {"form_class": ValidatedAdminImageField},
    }

    @admin.display(description="Form preview")
    def preview_link(self, obj):
        if not obj or not obj.pk:
            return "—"
        url = reverse("applications:apply_preview", args=[obj.pk])
        return format_html(
            '<a href="{}" target="_blank" rel="noopener" '
            'style="display:inline-flex;align-items:center;gap:6px;padding:7px 14px;'
            'background:#16213E;color:#FFD43B;border:2px solid #16213E;border-radius:6px;'
            'font-weight:700;font-size:13px;text-decoration:none;">'
            '&#128065; Preview application form &#8599;</a>'
            '<span style="margin-left:10px;color:#64748b;font-size:12px;">'
            'Opens in a new tab (shows saved changes only).</span>',
            url,
        )

    def get_list_display(self, request):
        base = list(super().get_list_display(request))

        def preview_column(obj):
            if obj and obj.pk and obj.event and obj.event.can_preview(request.user):
                url = reverse("applications:apply_preview", args=[obj.pk])
                return format_html(
                    '<a href="{}" target="_blank" rel="noopener" '
                    'style="display:inline-block;padding:3px 9px;background:#16213E;color:#FFD43B;'
                    'border-radius:4px;font-weight:700;font-size:11px;text-decoration:none;white-space:nowrap;">'
                    'Preview &#8599;</a>',
                    url,
                )
            return "—"

        preview_column.short_description = "Preview"
        return base + [preview_column]

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if obj and obj.pk and obj.event and obj.event.can_preview(request.user):
            ro.append("preview_link")
        return ro

    def get_fields(self, request, obj=None):
        fields = list(super().get_fields(request, obj))
        if obj and obj.pk and obj.event and obj.event.can_preview(request.user):
            if "preview_link" in fields:
                fields.remove("preview_link")
            fields.insert(0, "preview_link")
        return fields

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        if form.instance and form.instance.pk:
            form.instance.resequence_questions()

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "event" and not request.user.is_superuser:
            from django.db.models import Q
            from content.models import Event
            kwargs["queryset"] = Event.objects.filter(
                Q(owner=request.user) | Q(co_organizers=request.user)
            ).distinct()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        from django.db.models import Q
        return qs.filter(Q(event__owner=request.user) | Q(event__co_organizers=request.user)).distinct()


# ─────────────────────────────────────────────
#  QUESTION
# ─────────────────────────────────────────────

@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    change_list_template = "admin/applications/question/change_list.html"
    list_display = ("question_number", "title", "question_type", "is_required", "event_name", "form")
    list_display_links = ("title",)
    list_filter = ("form__event", "question_type", "is_required")
    search_fields = ("title", "form__event__title", "form__text_header")
    exclude = ("order",)
    ordering = ("form__event", "order", "id")

    @admin.display(description="Question #", ordering="order")
    def question_number(self, obj):
        num = obj.order or "—"
        return format_html("<strong>Question {}</strong>", num)

    @admin.display(description="Event", ordering="form__event__title")
    def event_name(self, obj):
        return obj.form.event.title if obj.form and obj.form.event else "—"

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if obj is not None and obj.is_builtin:
            return ("form", "title", "question_type", "choices", "help_text", "is_required")
        return ro

    def has_delete_permission(self, request, obj=None):
        # Block deleting the built-in Full Name / Email Address questions only when working
        # directly on Questions. Deleting a whole Event or Form must still be able to cascade
        # to its questions, so that permission check is left alone.
        if obj is not None and obj.is_builtin:
            match = getattr(request, "resolver_match", None)
            url_name = getattr(match, "url_name", "") or ""
            if not url_name or url_name.startswith("applications_question_"):
                return False
        return super().has_delete_permission(request, obj=obj)

    def delete_queryset(self, request, queryset):
        from django.contrib import messages
        affected_forms = set()
        deleted_count = 0
        skipped_builtin = 0
        for q in queryset.select_related("form"):
            if q.is_builtin:
                skipped_builtin += 1
                continue
            if q.form_id:
                affected_forms.add(q.form)
            super(Question, q).delete()
            deleted_count += 1
        for f in affected_forms:
            if f and f.pk:
                f.resequence_questions()
        if skipped_builtin:
            self.message_user(
                request,
                "First Name (#1), Last Name (#2), Other Names (#3), and Email Address (#4) are built-in questions and were kept intact.",
                level=messages.WARNING,
            )

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "form" and not request.user.is_superuser:
            from django.db.models import Q
            kwargs["queryset"] = Form.objects.filter(
                Q(event__owner=request.user) | Q(event__co_organizers=request.user)
            ).distinct()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related("form", "form__event")
        if request.user.is_superuser:
            return qs
        from django.db.models import Q
        return qs.filter(Q(form__event__owner=request.user) | Q(form__event__co_organizers=request.user)).distinct()

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        from django.db.models import Q

        base_qs = self.get_queryset(request)
        now = timezone.now()

        event_id = request.GET.get("form__event__id__exact") or request.GET.get("form__event__id")
        current_event = None
        if event_id:
            try:
                current_event = Event.objects.get(pk=int(event_id))
            except (Event.DoesNotExist, ValueError):
                pass

        extra_context["current_event"] = current_event
        has_active_query = any(k for k in request.GET.keys() if k not in ("e",))

        if current_event:
            ev_qs = base_qs.filter(form__event=current_event)
            ev_form = Form.objects.filter(event=current_event).order_by("-created_at").first()
            extra_context["current_event_form"] = ev_form
            extra_context["current_event_total"] = ev_qs.count()
            extra_context["current_event_required"] = ev_qs.filter(is_required=True).count()
            extra_context["current_event_optional"] = ev_qs.filter(is_required=False).count()
            if current_event.end_date:
                extra_context["current_event_is_passed"] = current_event.end_date < now
            elif current_event.start_date:
                extra_context["current_event_is_passed"] = current_event.start_date < now
            else:
                extra_context["current_event_is_passed"] = False
            extra_context["is_grouped_view"] = False
        elif not has_active_query:
            if request.user.is_superuser:
                accessible_events = Event.objects.all().order_by("-id")
            else:
                accessible_events = Event.objects.filter(
                    Q(owner=request.user) | Q(co_organizers=request.user)
                ).distinct().order_by("-id")

            grouped_events = []
            for ev in accessible_events:
                ev_questions = list(base_qs.filter(form__event=ev).order_by("order", "id"))
                ev_questions.sort(
                    key=lambda q: (
                        0 if q.is_builtin_first_name else (1 if q.is_builtin_last_name else (2 if q.is_builtin_other_names else (3 if q.is_builtin_email else 4))),
                        q.order,
                        q.id,
                    )
                )
                ev_form = Form.objects.filter(event=ev).order_by("-created_at").first()
                if ev.end_date:
                    ev_passed = ev.end_date < now
                elif ev.start_date:
                    ev_passed = ev.start_date < now
                else:
                    ev_passed = False

                req_count = sum(1 for q in ev_questions if q.is_required)
                opt_count = len(ev_questions) - req_count
                grouped_events.append({
                    "event": ev,
                    "form": ev_form,
                    "is_passed": ev_passed,
                    "total_questions": len(ev_questions),
                    "required_count": req_count,
                    "optional_count": opt_count,
                    "questions": ev_questions,
                })

            extra_context["grouped_events"] = grouped_events
            extra_context["is_grouped_view"] = True
        else:
            extra_context["is_grouped_view"] = False

        return super().changelist_view(request, extra_context=extra_context)


# ─────────────────────────────────────────────
#  ANSWER
# ─────────────────────────────────────────────

@admin.register(Answer)
class AnswerAdmin(admin.ModelAdmin):
    change_list_template = "admin/applications/answer/change_list.html"
    list_display = ("applicant_display", "question_title", "answer_preview", "event_name", "submitted_at")
    list_display_links = ("applicant_display", "question_title")
    list_filter = ("question__form__event", "question", "submitted_at")
    search_fields = ("applicant_email", "answer", "question__title", "question__form__event__title", "application__full_name")
    readonly_fields = ("submitted_at",)
    ordering = ("-submitted_at", "applicant_email", "question__order")

    @admin.display(description="Applicant", ordering="applicant_email")
    def applicant_display(self, obj):
        name = obj.application.full_name if obj.application and obj.application.full_name else ""
        if name:
            return format_html(
                '<strong>{}</strong><br><span style="color:#64748b;font-size:12px;">{}</span>',
                name,
                obj.applicant_email,
            )
        return obj.applicant_email

    @admin.display(description="Question", ordering="question__title")
    def question_title(self, obj):
        return obj.question.title if obj.question else "—"

    @admin.display(description="Answer")
    def answer_preview(self, obj):
        text = (obj.answer or "").strip()
        if not text:
            return format_html('<span style="color:#94a3b8;font-style:italic;">(empty)</span>')
        if len(text) > 90:
            return f"{text[:90]}…"
        return text

    @admin.display(description="Event", ordering="question__form__event__title")
    def event_name(self, obj):
        if obj.question and obj.question.form and obj.question.form.event:
            return obj.question.form.event.title
        if obj.application and obj.application.event:
            return obj.application.event.title
        return "—"

    def lookup_allowed(self, lookup, value, request=None):
        if lookup in ("applicant_email", "applicant_email__iexact"):
            return True
        return super().lookup_allowed(lookup, value, request=request)

    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related(
            "question", "question__form", "question__form__event", "application", "application__event"
        )
        if request.user.is_superuser:
            return qs
        from django.db.models import Q
        return qs.filter(Q(question__form__event__owner=request.user) | Q(question__form__event__co_organizers=request.user)).distinct()

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        from django.db.models import Q

        base_qs = self.get_queryset(request)
        now = timezone.now()

        event_id = request.GET.get("question__form__event__id__exact") or request.GET.get("question__form__event__id")
        selected_email = (request.GET.get("applicant_email") or "").strip()
        current_event = None
        if event_id:
            try:
                current_event = Event.objects.get(pk=int(event_id))
            except (Event.DoesNotExist, ValueError):
                pass

        extra_context["current_event"] = current_event
        has_active_query = any(k for k in request.GET.keys() if k not in ("e",))

        if current_event:
            ev_answers = base_qs.filter(question__form__event=current_event)
            if current_event.end_date:
                extra_context["current_event_is_passed"] = current_event.end_date < now
            elif current_event.start_date:
                extra_context["current_event_is_passed"] = current_event.start_date < now
            else:
                extra_context["current_event_is_passed"] = False

            if selected_email:
                # Level 3: Single applicant's full Q&A responses for this event
                person_answers = list(
                    ev_answers.filter(applicant_email__iexact=selected_email).order_by("question__order", "id")
                )
                app_obj = next((a.application for a in person_answers if a.application), None)
                if not app_obj:
                    app_obj = EventApplication.objects.filter(
                        event=current_event, email__iexact=selected_email
                    ).first()
                full_name = ""
                if app_obj and app_obj.full_name:
                    full_name = app_obj.full_name
                else:
                    for a in person_answers:
                        if a.question and "name" in a.question.title.lower() and a.answer.strip():
                            full_name = a.answer.strip()
                            break
                extra_context["answer_view_mode"] = "applicant_detail"
                extra_context["selected_applicant_email"] = selected_email
                extra_context["selected_applicant_name"] = full_name or selected_email
                extra_context["selected_applicant_app"] = app_obj
                extra_context["selected_applicant_answers"] = person_answers
                extra_context["selected_applicant_submitted_at"] = (
                    max((a.submitted_at for a in person_answers if a.submitted_at), default=None)
                )
            else:
                # Level 2: 1 row per applicant for this event
                # Group answers by lowercased applicant_email, newest submission first
                grouped_people = {}
                for ans in ev_answers.order_by("-submitted_at", "question__order", "id"):
                    key = (ans.applicant_email or "").strip().lower()
                    if not key:
                        continue
                    if key not in grouped_people:
                        grouped_people[key] = {
                            "email": ans.applicant_email.strip(),
                            "full_name": ans.application.full_name if ans.application and ans.application.full_name else "",
                            "application": ans.application,
                            "answer_count": 0,
                            "submitted_at": ans.submitted_at,
                        }
                    entry = grouped_people[key]
                    entry["answer_count"] += 1
                    if not entry["full_name"] and ans.question and "name" in ans.question.title.lower() and (ans.answer or "").strip():
                        entry["full_name"] = ans.answer.strip()
                    if not entry["application"] and ans.application:
                        entry["application"] = ans.application
                    if ans.submitted_at and (entry["submitted_at"] is None or ans.submitted_at > entry["submitted_at"]):
                        entry["submitted_at"] = ans.submitted_at

                # Backfill application status if needed
                apps_by_email = {
                    (ap.email or "").strip().lower(): ap
                    for ap in EventApplication.objects.filter(event=current_event)
                }
                applicants_list = []
                for key, entry in grouped_people.items():
                    if not entry["application"] and key in apps_by_email:
                        entry["application"] = apps_by_email[key]
                        if not entry["full_name"] and entry["application"].full_name:
                            entry["full_name"] = entry["application"].full_name
                    entry["display_name"] = entry["full_name"] or entry["email"]
                    applicants_list.append(entry)

                extra_context["answer_view_mode"] = "event_applicants"
                extra_context["event_applicants"] = applicants_list
                extra_context["current_event_respondents"] = len(applicants_list)
                extra_context["current_event_total_answers"] = ev_answers.count()

            extra_context["is_grouped_view"] = False
        elif not has_active_query:
            if request.user.is_superuser:
                accessible_events = Event.objects.all().order_by("-id")
            else:
                accessible_events = Event.objects.filter(
                    Q(owner=request.user) | Q(co_organizers=request.user)
                ).distinct().order_by("-id")

            grouped_events = []
            for ev in accessible_events:
                ev_answers = base_qs.filter(question__form__event=ev)
                tot = ev_answers.count()
                distinct_emails = {
                    (em or "").strip().lower()
                    for em in ev_answers.values_list("applicant_email", flat=True)
                    if em
                }
                latest_submitted = ev_answers.order_by("-submitted_at").values_list("submitted_at", flat=True).first()
                if ev.end_date:
                    ev_passed = ev.end_date < now
                elif ev.start_date:
                    ev_passed = ev.start_date < now
                else:
                    ev_passed = False

                grouped_events.append({
                    "event": ev,
                    "is_passed": ev_passed,
                    "total_answers": tot,
                    "respondent_count": len(distinct_emails),
                    "latest_submitted": latest_submitted,
                })

            extra_context["answer_view_mode"] = "grouped_events"
            extra_context["grouped_events"] = grouped_events
            extra_context["is_grouped_view"] = True
        else:
            extra_context["answer_view_mode"] = "flat"
            extra_context["is_grouped_view"] = False

        return super().changelist_view(request, extra_context=extra_context)


# ─────────────────────────────────────────────
#  ORGANIZER APPLICATION
# ─────────────────────────────────────────────

class OrganizerApplicationChangelistForm(forms.ModelForm):
    class Meta:
        model = OrganizerApplication
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            if self.instance.status in ("approved", "rejected"):
                if "status" in self.fields:
                    self.fields["status"].disabled = True


@admin.register(OrganizerApplication)
class OrganizerApplicationAdmin(admin.ModelAdmin):
    form = OrganizerApplicationChangelistForm
    list_display = (
        "lead_first_name",
        "lead_last_name",
        "lead_email",
        "workshop_type",
        "expected_attendees",
        "proposed_date",
        "has_organized_before",
        "previous_event",
        "target_country",
        "target_state",
        "status",
        "submitted_at",
    )
    list_filter = ("status", "workshop_type", "has_organized_before", "target_country")
    list_editable = ("status",)
    search_fields = (
        "lead_first_name",
        "lead_last_name",
        "lead_email",
        "target_country",
        "target_state",
        "proposed_venue",
        "proposed_partners",
        "proposed_sponsors",
        "proposed_coaches_volunteers",
    )
    readonly_fields = ("team_members_display", "submitted_at", "updated_at")
    actions = ["approve_organizer_applications", "reject_organizer_applications"]

    fieldsets = (
        ("Lead Organizer", {
            "fields": ("lead_first_name", "lead_last_name", "lead_email")
        }),
        ("Team Members", {
            "fields": ("team_members_display",),
        }),
        ("Workshop Details & Capacity", {
            "fields": ("workshop_type", "expected_attendees", "prerequisites_confirmed", "commitment_signed")
        }),
        ("Experience & Target Location", {
            "fields": ("has_organized_before", "previous_event", "target_country", "target_state")
        }),
        ("Proposed Workshop Plan", {
            "fields": (
                "proposed_date",
                "proposed_venue",
                "proposed_partners",
                "proposed_sponsors",
                "proposed_coaches_volunteers",
            )
        }),
        ("Status", {
            "fields": ("status", "submitted_at", "updated_at")
        }),
    )

    def get_changelist_form(self, request, **kwargs):
        return OrganizerApplicationChangelistForm

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if obj and obj.status in ("approved", "rejected"):
            if "status" not in ro:
                ro.append("status")
        return ro

    @admin.action(description="Approve selected organizer applications (pending only)")
    def approve_organizer_applications(self, request, queryset):
        pending_qs = queryset.filter(status="pending")
        count = 0
        for app in pending_qs:
            app.status = "approved"
            app.save()
            count += 1
        skipped = queryset.count() - count
        if skipped > 0:
            self.message_user(
                request,
                f"{count} pending organizer application(s) approved. "
                f"{skipped} application(s) were already finalized (approved/rejected) and remained unchanged."
            )
        else:
            self.message_user(request, f"{count} organizer application(s) approved.")

    @admin.action(description="Reject selected organizer applications (pending only)")
    def reject_organizer_applications(self, request, queryset):
        pending_qs = queryset.filter(status="pending")
        count = 0
        for app in pending_qs:
            app.status = "rejected"
            app.save()
            count += 1
        skipped = queryset.count() - count
        if skipped > 0:
            self.message_user(
                request,
                f"{count} pending organizer application(s) rejected. "
                f"{skipped} application(s) were already finalized (approved/rejected) and remained unchanged."
            )
        else:
            self.message_user(request, f"{count} organizer application(s) rejected.")

    @admin.display(description="Team Members")
    def team_members_display(self, obj):
        from django.utils.html import escape
        members = obj.team_members
        if not members or not isinstance(members, list):
            return format_html('<span style="color: #64748b; font-style: italic;">No additional team members provided.</span>')

        rows = []
        for idx, m in enumerate(members, 1):
            if isinstance(m, dict):
                first = escape(str(m.get("first_name", ""))).strip()
                last = escape(str(m.get("last_name", ""))).strip()
                email = escape(str(m.get("email", ""))).strip()
                full_name = f"{first} {last}".strip() or "Unnamed"
                email_link = f'<a href="mailto:{email}" style="color: #0284c7; text-decoration: underline; font-weight: 600;">{email}</a>' if email else '—'
                rows.append(
                    f'<tr style="border-bottom: 1.5px solid #e2e8f0; background: #ffffff;">'
                    f'<td style="padding: 10px 16px; font-weight: 800; color: #16213E; font-family: monospace;">#{idx}</td>'
                    f'<td style="padding: 10px 16px; font-weight: 700; color: #16213E;">{full_name}</td>'
                    f'<td style="padding: 10px 16px;">{email_link}</td>'
                    f'</tr>'
                )

        if not rows:
            return format_html('<span style="color: #64748b; font-style: italic;">No additional team members provided.</span>')

        html = (
            f'<div style="max-width: 650px; background: #ffffff; border: 2px solid #16213E; box-shadow: 3px 3px 0 #16213E; margin-top: 4px;">'
            f'<table style="width: 100%; border-collapse: collapse; font-size: 13px;">'
            f'<thead>'
            f'<tr style="background: #16213E; color: #ffffff; text-transform: uppercase; font-size: 11px; letter-spacing: 0.05em;">'
            f'<th style="padding: 10px 16px; text-align: left; width: 45px;">#</th>'
            f'<th style="padding: 10px 16px; text-align: left;">Full Name</th>'
            f'<th style="padding: 10px 16px; text-align: left;">Email Address</th>'
            f'</tr>'
            f'</thead>'
            f'<tbody>'
            f'{"".join(rows)}'
            f'</tbody>'
            f'</table>'
            f'</div>'
        )
        return mark_safe(html)

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        return qs.none()


@admin.register(PortalNotification)
class PortalNotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "audience", "event", "recipient", "level", "is_active", "read_count", "created_at")
    list_filter = ("audience", "level", "is_active", "event", "created_at")
    list_editable = ("is_active",)
    search_fields = ("title", "message", "event__title", "recipient__username", "recipient__email")
    readonly_fields = ("created_by", "created_at", "read_count")

    fieldsets = (
        ("Notification Content", {
            "fields": ("title", "message", "level", "is_active"),
        }),
        ("Audience Targeting", {
            "fields": ("audience", "event", "recipient"),
            "description": (
                "Choose 'All Approved Participants' to broadcast to everyone in the portal, "
                "'Specific Event Participants' to notify attendees of one workshop, or "
                "'Specific Participant' for a direct message."
            ),
        }),
        ("Optional Action Button", {
            "fields": ("action_label", "action_url"),
            "classes": ("collapse",),
            "description": "Optionally include a clickable button inside the notification card.",
        }),
        ("Audit & Read Stats", {
            "fields": ("read_count", "created_by", "created_at"),
        }),
    )

    @admin.display(description="Reads")
    def read_count(self, obj):
        if not obj or not obj.pk:
            return 0
        return obj.reads.count()

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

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

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        return qs.none()



