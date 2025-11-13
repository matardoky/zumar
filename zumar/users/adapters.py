
"""Adapters allauth personnalisés pour multi-tenant."""
from typing import Any
from django.conf import settings
from django.http import HttpRequest
from django.urls import reverse
from allauth.account.adapter import DefaultAccountAdapter
from allauth.mfa.adapter import DefaultMFAAdapter


class AccountAdapter(DefaultAccountAdapter):
    """Adapter allauth personnalisé pour multi-tenant."""
    
    def is_open_for_signup(self, request: HttpRequest) -> bool:
        """Autoriser inscription uniquement sur schéma public."""
        tenant = getattr(request, "tenant", None)
        if tenant and tenant.schema_name != settings.PUBLIC_SCHEMA_NAME:
            return False
        return getattr(settings, "ACCOUNT_ALLOW_REGISTRATION", True)
    
    def get_login_redirect_url(self, request: HttpRequest) -> str:
        """
        Redirection après login avec auto-détection du tenant.

        FLUX OPTIMISÉ:
        1. User se connecte sur PUBLIC avec son email unique
        2. Django détecte automatiquement son/ses tenant(s)
        3. Redirige vers le tenant approprié
        """
        user = request.user
        tenant = getattr(request, "tenant", None)

        # Vérifier si l'email est vérifié
        if not user.emailaddress_set.filter(verified=True).exists():
            return reverse("account_email")

        # ============================================================================
        # CAS 1: Login depuis un TENANT (domaine spécifique)
        # ============================================================================
        if tenant and tenant.schema_name != settings.PUBLIC_SCHEMA_NAME:
            # Vérifier que l'user a accès à CE tenant
            if not user.tenants.filter(id=tenant.id).exists():
                # User n'a pas accès à ce tenant
                from django.contrib import messages
                messages.error(request, "Vous n'avez pas accès à ce centre.")
                return reverse("account_logout")

            # Vérifier MFA si obligatoire sur ce tenant
            if tenant.enforce_mfa:
                try:
                    from allauth.mfa.models import Authenticator
                    if not Authenticator.objects.filter(user=user).exists():
                        return reverse("mfa_activate_totp")
                except ImportError:
                    # MFA non installé, ignorer la vérification
                    pass

            # Tout est OK, aller au dashboard
            return reverse("home")

        # ============================================================================
        # CAS 2: Login depuis PUBLIC → Auto-détection tenant
        # ============================================================================
        # Exclure le tenant PUBLIC de la liste des tenants disponibles
        user_tenants = user.tenants.filter(
            is_active=True
        ).exclude(
            schema_name=settings.PUBLIC_SCHEMA_NAME
        )
        tenant_count = user_tenants.count()

        if tenant_count == 0:
            # User n'a accès à aucun tenant
            from django.contrib import messages
            messages.warning(
                request,
                "Vous n'avez accès à aucun centre. Contactez votre administrateur."
            )
            return reverse("home")  # Retour à l'accueil public

        elif tenant_count == 1:
            # UN SEUL tenant → Redirection automatique vers son domaine avec session token
            tenant = user_tenants.first()
            domain = tenant.domains.filter(is_primary=True).first()

            if domain:
                # Utiliser directement la session_key Django comme token
                # La session est stockée dans le schéma public et sera
                # récupérée par le tenant avec schema_context('public')
                if not request.session.session_key:
                    request.session.save()

                session_token = request.session.session_key

                # Construire l'URL de callback avec le token
                protocol = "https" if request.is_secure() else "http"
                port = ":3000" if settings.DEBUG else ""
                tenant_url = f"{protocol}://{domain.domain}{port}/auth/callback/?session_token={session_token}"

                # Retourner l'URL complète pour redirection externe avec token
                return tenant_url
            else:
                from django.contrib import messages
                messages.error(request, "Configuration de domaine manquante pour votre centre.")
                return reverse("home")

        else:
            # PLUSIEURS tenants → Afficher liste de sélection
            return reverse("tenants:select_tenant")
    
    def get_logout_redirect_url(self, request: HttpRequest) -> str:
        """Redirection après logout."""
        tenant = getattr(request, "tenant", None)
        if tenant and tenant.schema_name != settings.PUBLIC_SCHEMA_NAME:
            return reverse("account_login")  # ✅ Nom d'URL allauth
        return reverse("home")  # ✅ Page d'accueil publique
    
    def get_email_confirmation_url(self, request: HttpRequest, emailconfirmation) -> str:
        """URL de confirmation email tenant-aware."""
        url = super().get_email_confirmation_url(request, emailconfirmation)

        tenant = getattr(request, "tenant", None)
        if tenant and tenant.schema_name != settings.PUBLIC_SCHEMA_NAME:
            # Remplacer le domaine par celui du tenant
            from urllib.parse import urlparse, urlunparse
            parsed = urlparse(url)
            tenant_domain = tenant.domains.filter(is_primary=True).first()
            if tenant_domain:
                scheme = "https" if request.is_secure() else "http"
                # Ajouter le port en mode développement
                port = ":3000" if settings.DEBUG else ""
                new_netloc = f"{tenant_domain.domain}{port}"
                url = urlunparse((scheme, new_netloc, parsed.path, parsed.params, parsed.query, parsed.fragment))

        return url
    
    def save_user(self, request: HttpRequest, user: Any, form: Any, commit: bool = True) -> Any:
        """Associer l'utilisateur au tenant lors de l'inscription."""
        user = super().save_user(request, user, form, False)
        
        if commit:
            user.save()
            tenant = getattr(request, "tenant", None)
            if tenant and tenant.schema_name != settings.PUBLIC_SCHEMA_NAME:
                user.tenants.add(tenant)
        
        return user


class MFAAdapter(DefaultMFAAdapter):
    """Adapter MFA personnalisé pour forcer MFA par tenant."""
    
    def is_mfa_enabled(self, user: Any, types: list = None) -> bool:
        """Vérifier si MFA est requis pour ce tenant."""
        tenant = getattr(self.request, "tenant", None)

        if tenant and tenant.enforce_mfa:
            # MFA obligatoire, vérifier si configuré
            # django-allauth utilise 'authenticator_set' pour TOTP
            try:
                from allauth.mfa.models import Authenticator
                return Authenticator.objects.filter(user=user).exists()
            except ImportError:
                # MFA non installé
                return False

        return super().is_mfa_enabled(user, types)
    
    def get_mfa_redirect_url(self, request: HttpRequest, stage: str) -> str:
        """Redirection après activation/configuration MFA."""
        if stage == "activate":
            # Après activation réussie du MFA
            return reverse("home")
        
        return super().get_mfa_redirect_url(request, stage)