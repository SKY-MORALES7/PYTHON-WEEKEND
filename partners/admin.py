from django.contrib import admin
from django.db import models
from core.widgets import ValidatedAdminImageField, render_admin_list_thumbnail
from .models import Partner


@admin.register(Partner)
class PartnerAdmin(admin.ModelAdmin):
    list_display = ["logo_thumb", "name", "category", "active"]
    list_display_links = ["logo_thumb", "name"]
    list_editable = ["active", "category"]
    list_filter = ["category", "active"]
    search_fields = ["name", "tagline"]
    list_per_page = 25
    formfield_overrides = {
        models.ImageField: {"form_class": ValidatedAdminImageField},
    }

    @admin.display(description="Logo")
    def logo_thumb(self, obj):
        return render_admin_list_thumbnail(obj.logo, alt=obj.name, fit="contain")

    def get_changelist(self, request, **kwargs):
        BaseCL = super().get_changelist(request, **kwargs)
        if not request.user.is_authenticated or request.user.is_superuser:
            return BaseCL

        from django.db.models import Case, IntegerField, Value, When

        class ScopedPartnerChangeList(BaseCL):
            def get_queryset(self, request):
                qs = super().get_queryset(request)
                return qs.annotate(
                    _is_my=Case(
                        When(created_by=request.user, then=Value(0)),
                        default=Value(1),
                        output_field=IntegerField(),
                    )
                ).order_by("_is_my", *self.get_ordering(request, qs))

        return ScopedPartnerChangeList

    def get_changelist_form(self, request, **kwargs):
        FormClass = super().get_changelist_form(request, **kwargs)

        class ScopedPartnerChangelistForm(FormClass):
            def __init__(self, *f_args, **f_kwargs):
                super().__init__(*f_args, **f_kwargs)
                if not request.user.is_superuser:
                    if self.instance and self.instance.pk and self.instance.created_by_id != request.user.id:
                        if "active" in self.fields:
                            del self.fields["active"]
                        if "category" in self.fields:
                            del self.fields["category"]

        return ScopedPartnerChangelistForm

    def has_view_permission(self, request, obj=None):
        return True

    def has_change_permission(self, request, obj=None):
        if obj is None or request.user.is_superuser:
            return True
        return obj.created_by_id == request.user.id

    def has_delete_permission(self, request, obj=None):
        if obj is None or request.user.is_superuser:
            return True
        return obj.created_by_id == request.user.id

    def get_exclude(self, request, obj=None):
        exclude = list(super().get_exclude(request, obj) or [])
        if not request.user.is_superuser and "created_by" not in exclude:
            exclude.append("created_by")
        return exclude

    def get_readonly_fields(self, request, obj=None):
        if not request.user.is_superuser and obj and obj.created_by_id != request.user.id:
            return [f.name for f in self.model._meta.fields if f.name != "created_by"]
        return super().get_readonly_fields(request, obj)

    def save_model(self, request, obj, form, change):
        if not change and (not request.user.is_superuser or not obj.created_by):
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
