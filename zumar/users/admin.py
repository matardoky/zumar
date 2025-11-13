from allauth.account.decorators import secure_admin_login
from django.conf import settings
from django.contrib import admin
from django.contrib.auth import admin as auth_admin
from django.utils.translation import gettext_lazy as _

from .forms import UserAdminChangeForm
from .forms import UserAdminCreationForm
from .models import User

if settings.DJANGO_ADMIN_FORCE_ALLAUTH:
    # Force the `admin` sign in process to go through the `django-allauth` workflow:
    # https://docs.allauth.org/en/latest/common/admin.html#admin
    admin.autodiscover()
    admin.site.login = secure_admin_login(admin.site.login)  # type: ignore[method-assign]


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    """
    Admin pour User (UserProfile de django-tenant-users).

    Note: UserProfile n'a pas is_staff/is_superuser/groups/user_permissions
    Ces permissions sont gérées PER TENANT via UserTenantPermissions.
    """
    form = UserAdminChangeForm
    add_form = UserAdminCreationForm

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (_("Personal info"), {"fields": ("name",)}),
        (
            _("Medical info"),
            {
                "fields": ("rpps_number", "speciality", "phone_number"),
            },
        ),
        (
            _("Multi-tenant"),
            {
                "fields": ("tenants", "is_verified"),
                "description": _(
                    "Permissions per tenant (is_staff, is_superuser) are managed via "
                    "UserTenantPermissions in the tenant_users.permissions app."
                ),
            },
        ),
        (
            _("Status"),
            {
                "fields": ("is_active",),
            },
        ),
        (_("Important dates"), {"fields": ("last_login",)}),
    )

    list_display = ["email", "name", "is_active", "is_verified", "tenant_count"]
    list_filter = ["is_active", "is_verified"]
    search_fields = ["email", "name", "rpps_number"]
    ordering = ["email"]
    filter_horizontal = ["tenants"]

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "password1", "password2"),
            },
        ),
    )

    def tenant_count(self, obj):
        """Nombre de tenants auxquels l'utilisateur a accès."""
        return obj.tenants.count()
    tenant_count.short_description = _("Tenants")
