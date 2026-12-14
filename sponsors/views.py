from django.db.models import Case, IntegerField, Value, When
from django.views.generic import ListView

from .models import Sponsor


SPONSOR_TIERS_META = [
    {
        "key": "platinum",
        "label": "Platinum",
        "heading": "Platinum Sponsors",
        "bg": "#16213E",
        "fg": "#FFFFFF",
        "accent": "#16213E",
        "summary": (
            "Headline programme sponsors funding multiple workshops, participant laptops or "
            "connectivity, and regional expansion across the year."
        ),
    },
    {
        "key": "gold",
        "label": "Gold",
        "heading": "Gold Sponsors",
        "bg": "#FFD43B",
        "fg": "#16213E",
        "accent": "#FFB800",
        "summary": (
            "Major workshop sponsors underwriting full local events, venue costs, catering, "
            "and participant learning kits."
        ),
    },
    {
        "key": "silver",
        "label": "Silver",
        "heading": "Silver Sponsors",
        "bg": "#E2E8F0",
        "fg": "#16213E",
        "accent": "#64748B",
        "summary": (
            "Supporting sponsors contributing toward workshop meals, internet access, "
            "participant swag, or mentor logistics."
        ),
    },
    {
        "key": "community",
        "label": "Community",
        "heading": "Community Sponsors",
        "bg": "#306998",
        "fg": "#FFFFFF",
        "accent": "#306998",
        "summary": (
            "Micro-sponsors, local businesses, and individual backers helping cover essential "
            "workshop supplies so every seat stays 100% free."
        ),
    },
]


class SponsorListView(ListView):
    model = Sponsor
    template_name = "sponsors/list.html"
    context_object_name = "sponsors"

    def get_queryset(self):
        tier_rank = Case(
            When(tier="platinum", then=Value(1)),
            When(tier="gold", then=Value(2)),
            When(tier="silver", then=Value(3)),
            When(tier="community", then=Value(4)),
            default=Value(5),
            output_field=IntegerField(),
        )
        return (
            Sponsor.objects.filter(active=True)
            .annotate(tier_rank=tier_rank)
            .order_by("tier_rank", "name")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        sponsors_list = list(context["sponsors"])
        by_tier = {}
        for sp in sponsors_list:
            by_tier.setdefault(sp.tier, []).append(sp)

        tier_groups = []
        for meta in SPONSOR_TIERS_META:
            items = by_tier.get(meta["key"], [])
            if items:
                tier_groups.append({**meta, "sponsors": items})

        context["sponsor_tiers_guide"] = SPONSOR_TIERS_META
        context["tier_groups"] = tier_groups
        return context
