"""
URLs pour les schémas TENANT (centres d'imagerie).

Accessible sur les domaines des tenants : centre-paris.imagerie-medicale.fr

ARCHITECTURE :
- Chaque tenant a son propre schéma PostgreSQL isolé
- Les users arrivent ici APRÈS s'être connectés sur le schéma public
- Contient uniquement les données et fonctionnalités du centre
- API REST spécifique au centre
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.urls import include, path
from django.views import defaults as default_views
from django.views.generic import TemplateView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.authtoken.views import obtain_auth_token
from zumar.users.views import auth_callback

urlpatterns = [
    # ============================================================================
    # DASHBOARD DU CENTRE
    # ============================================================================
    path("", TemplateView.as_view(template_name="dashboard/home.html"), name="home"),

    # ============================================================================
    # AUTH CALLBACK - Authentification cross-domain
    # ============================================================================
    # Reçoit le session token depuis le domaine public et restaure la session
    path("auth/callback/", auth_callback, name="auth_callback"),

    # ============================================================================
    # DJANGO ADMIN DU CENTRE - DÉSACTIVÉ POUR L'INSTANT
    # ============================================================================
    # Sera activé plus tard quand il y aura des apps métier à gérer
    # (patients, examens, diagnostics, etc.)
    # Utiliser TenantAdminMixin pour les ModelAdmin
    # path("admin/", admin.site.urls),

    # ============================================================================
    # PAGES (pour compatibilité avec base.html)
    # ============================================================================
    path("about/", TemplateView.as_view(template_name="pages/about.html"), name="about"),
    path("pricing/", TemplateView.as_view(template_name="pages/pricing.html"), name="pricing"),
    path("contact/", TemplateView.as_view(template_name="pages/contact.html"), name="contact"),

    # ============================================================================
    # AUTHENTICATION - allauth (fallback)
    # ============================================================================
    # Disponible sur le tenant pour :
    # - Logout (users peuvent se déconnecter depuis n'importe où)
    # - MFA (vérification depuis le tenant)
    # ⚠️ Login/Signup se font sur le schéma PUBLIC, pas ici
    path("accounts/", include("allauth.urls")),

    # ============================================================================
    # USER PROFILE
    # ============================================================================
    path("users/", include("zumar.users.urls", namespace="users")),

    # ============================================================================
    # APPS MÉTIER DU CENTRE
    # ============================================================================
    # Décommenter au fur et à mesure de l'implémentation
    # path("patients/", include("zumar.patients.urls", namespace="patients")),
    # path("examens/", include("zumar.examens.urls", namespace="examens")),
    # path("diagnostics/", include("zumar.diagnostics.urls", namespace="diagnostics")),
    # path("rapports/", include("zumar.rapports.urls", namespace="rapports")),
    # path("settings/", include("zumar.centre_settings.urls", namespace="settings")),

    # ============================================================================
    # MEDIA FILES
    # ============================================================================
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),
]

# ==============================================================================
# API REST DU CENTRE
# ==============================================================================
urlpatterns += [
    # API base
    path("api/", include("config.api_router")),

    # Token authentication
    path("api/auth-token/", obtain_auth_token, name="obtain_auth_token"),

    # Documentation OpenAPI / Swagger
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
]

# ==============================================================================
# DEVELOPMENT ONLY
# ==============================================================================
if settings.DEBUG:
    # Static files
    urlpatterns += staticfiles_urlpatterns()

    # Django Debug Toolbar
    if "debug_toolbar" in settings.INSTALLED_APPS:
        import debug_toolbar
        urlpatterns = [
            path("__debug__/", include(debug_toolbar.urls)),
            *urlpatterns,
        ]

    # Error pages (pour tester le rendu)
    urlpatterns += [
        path("400/", default_views.bad_request, kwargs={"exception": Exception("Bad Request!")}),
        path("403/", default_views.permission_denied, kwargs={"exception": Exception("Permission Denied")}),
        path("404/", default_views.page_not_found, kwargs={"exception": Exception("Page not Found")}),
        path("500/", default_views.server_error),
    ]
