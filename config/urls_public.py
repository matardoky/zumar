"""
URLs pour le schéma PUBLIC uniquement.

Accessible sur le domaine principal : app.imagerie-medicale.fr

ARCHITECTURE :
- Ce schéma PUBLIC sert de "hub central" pour l'authentification
- Les utilisateurs se connectent ici, puis sont redirigés vers leur tenant
- Contient l'admin global pour les superusers
- Pas d'accès aux données métier (patients, examens, etc.)
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    # ============================================================================
    # LANDING PAGES & MARKETING
    # ============================================================================
    path("", TemplateView.as_view(template_name="pages/home.html"), name="home"),
    path("about/", TemplateView.as_view(template_name="pages/about.html"), name="about"),
    path("pricing/", TemplateView.as_view(template_name="pages/pricing.html"), name="pricing"),
    path("contact/", TemplateView.as_view(template_name="pages/contact.html"), name="contact"),

    # ============================================================================
    # DJANGO ADMIN - Gestion globale (superusers uniquement)
    # ============================================================================
    # Permet de gérer :
    # - Tous les utilisateurs (schéma public)
    # - Tous les tenants (centres)
    # - Assignation users <-> tenants
    # ⚠️ Les superusers peuvent voir TOUS les tenants
    path(settings.ADMIN_URL, admin.site.urls),

    # ============================================================================
    # AUTHENTICATION - django-allauth
    # ============================================================================
    # L'authentification se fait UNIQUEMENT sur le schéma public
    # Puis redirection vers le tenant approprié
    path("accounts/", include("allauth.urls")),

    # ============================================================================
    # TENANT MANAGEMENT
    # ============================================================================
    # Flux Tenant-First simplifié :
    # /tenants/list/ : Lister tous les centres disponibles AVANT login
    # /tenants/select/ : Fallback - choisir après login (rare)
    # /tenants/provision/ : Onboarding nouveau centre
    path("tenants/", include("zumar.tenants.urls", namespace="tenants")),

    # ============================================================================
    # MEDIA FILES
    # ============================================================================
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),
]

# ==============================================================================
# DEVELOPMENT ONLY
# ==============================================================================
if settings.DEBUG:
    urlpatterns += staticfiles_urlpatterns()

    # Django Debug Toolbar
    if "debug_toolbar" in settings.INSTALLED_APPS:
        import debug_toolbar
        urlpatterns = [
            path("__debug__/", include(debug_toolbar.urls)),
            *urlpatterns,
        ]
