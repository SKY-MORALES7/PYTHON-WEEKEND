from django.conf import settings
from django.db import models


class Partner(models.Model):
    CATEGORY_CHOICES = [
        ("global", "Global Partner"),
        ("event", "Event Partner"),
        ("community_supporter", "Community Supporter"),
    ]

    name = models.CharField(max_length=200)
    logo = models.ImageField(upload_to="partners/", blank=True, null=True)
    website = models.URLField(blank=True)
    tagline = models.CharField(max_length=300, blank=True)
    category = models.CharField(
        max_length=30,
        choices=CATEGORY_CHOICES,
        default="community_supporter",
        help_text="Used to group this partner on the Our Partners page.",
    )
    active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="partners",
        help_text="The admin/organizer who added this partner.",
    )

    class Meta:
        ordering = ["category", "name"]
        verbose_name = "Partner"
        verbose_name_plural = "Partners"

    def __str__(self):
        return self.name
