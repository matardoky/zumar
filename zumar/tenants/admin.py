from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import Client, Domain


class DomainInline(admin.TabularInline):
    """Inline pour gérer les domaines d'un tenant."""
    model = Domain
    extra = 1
    fields = ["domain", "is_primary"]


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    """Admin pour les centres d'imagerie (tenants)."""
    list_display = [
        "name",
        "schema_name",
        "is_active",
        "subscription_type",
        "paid_until",
        "created",
    ]
    list_filter = ["is_active", "subscription_type", "enforce_mfa"]
    search_fields = ["name", "schema_name", "siret", "finess_number"]
    readonly_fields = ["schema_name", "slug", "owner", "created", "modified"]
    inlines = [DomainInline]

    fieldsets = (
        (None, {"fields": ("name", "schema_name", "slug")}),
        (
            _("Ownership"),
            {
                "fields": ("owner",),
                "description": _("⚠️ Obligatoire : Sélectionnez le propriétaire principal du tenant. Créez d'abord un User si nécessaire."),
            },
        ),
        (
            _("Legal information"),
            {
                "fields": ("siret", "finess_number", "legal_entity"),
            },
        ),
        (
            _("Contact"),
            {
                "fields": ("address", "city", "postal_code", "phone", "email"),
            },
        ),
        (
            _("Subscription"),
            {
                "fields": ("subscription_type", "paid_until", "is_active"),
            },
        ),
        (
            _("Security"),
            {
                "fields": ("enforce_mfa", "session_timeout_minutes", "max_failed_login_attempts"),
            },
        ),
        (_("Important dates"), {"fields": ("created", "modified")}),
    )

    def get_readonly_fields(self, request, obj=None):
        """Le schema_name et owner ne peuvent pas être modifiés après création."""
        if obj:  # Editing an existing object
            return self.readonly_fields + ["owner"]
        return self.readonly_fields

    def save_model(self, request, obj, form, change):
        """Automatiquement lier l'owner au tenant après création."""
        is_new = obj.pk is None
        super().save_model(request, obj, form, change)

        if is_new and obj.owner:
            # Lier automatiquement l'owner au tenant avec permissions admin
            obj.add_user(obj.owner, is_staff=True, is_superuser=True)


@admin.register(Domain)
class DomainAdmin(admin.ModelAdmin):
    """Admin pour les domaines des tenants."""
    list_display = ["domain", "tenant", "is_primary"]
    list_filter = ["is_primary"]
    search_fields = ["domain", "tenant__name"]
