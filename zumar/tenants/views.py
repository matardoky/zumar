"""Vues pour la gestion des tenants."""
import logging
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect
from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.views.generic import FormView, TemplateView
from django.urls import reverse_lazy
from django.db import IntegrityError

from .models import Client
from .forms import TenantProvisionForm
from .services import TenantCreationService

logger = logging.getLogger(__name__)


def list_centres_view(request: HttpRequest) -> HttpResponse:
    """
    Liste tous les centres actifs - Page marketing/découverte.

    Cette page est purement informative et permet aux visiteurs
    de découvrir les centres disponibles. Pour se connecter, les
    utilisateurs vont sur /accounts/login/ avec leur email unique.
    """
    centres = Client.objects.filter(is_active=True).order_by("name")

    city = request.GET.get("city")
    if city:
        centres = centres.filter(city__icontains=city)

    # Liste des villes non vides pour le filtre
    cities = (
        Client.objects.filter(is_active=True)
        .exclude(city__isnull=True)
        .exclude(city__exact='')
        .values_list("city", flat=True)
        .distinct()
        .order_by("city")
    )

    context = {
        "centres": centres,
        "cities": cities,
    }
    return render(request, "tenants/list_centres.html", context)


@login_required
def select_tenant_view(request: HttpRequest) -> HttpResponse:
    """
    Sélection de tenant pour utilisateurs multi-tenants.

    APPELÉE AUTOMATIQUEMENT par AccountAdapter.get_login_redirect_url()
    quand un utilisateur a accès à PLUSIEURS tenants.

    Affiche uniquement les tenants auxquels l'utilisateur a accès.
    """
    from django.conf import settings

    # Exclure le tenant PUBLIC de la liste
    user_tenants = request.user.tenants.filter(
        is_active=True
    ).exclude(
        schema_name=settings.PUBLIC_SCHEMA_NAME
    )

    if request.method == "POST":
        tenant_id = request.POST.get("tenant_id")
        try:
            tenant = user_tenants.get(id=tenant_id)
            return _redirect_to_tenant(request, tenant)

        except Client.DoesNotExist:
            messages.error(request, "Tenant invalide ou accès non autorisé.")

    # Redirection automatique si un seul tenant
    if user_tenants.count() == 1:
        tenant = user_tenants.first()
        return _redirect_to_tenant(request, tenant)

    context = {
        "tenants": user_tenants,
    }
    return render(request, "tenants/select_tenant.html", context)


def _redirect_to_tenant(request: HttpRequest, tenant: Client) -> HttpResponse:
    """
    Redirige vers le domaine principal du tenant.

    Helper function pour éviter la duplication de code.
    """
    from django.conf import settings

    domain = tenant.domains.filter(is_primary=True).first()

    if not domain:
        messages.error(request, "Ce tenant n'a pas de domaine configuré.")
        return redirect('home')

    protocol = "https" if request.is_secure() else "http"
    # Ajouter le port en mode développement
    port = ":3000" if settings.DEBUG else ""
    tenant_url = f"{protocol}://{domain.domain}{port}"
    return redirect(tenant_url)


# ==============================================================================
# TENANT PROVISIONING (Création de nouveau centre)
# ==============================================================================

class TenantProvisionView(FormView):
    """
    Vue de création de tenant avec feedback asynchrone.

    Accessible publiquement pour permettre l'inscription de nouveaux centres.
    """
    template_name = "tenants/provision_tenant.html"
    form_class = TenantProvisionForm
    success_url = reverse_lazy('tenants:provision_success')

    def form_valid(self, form):
        """Traite la soumission du formulaire."""
        try:
            # Créer le tenant via le service
            service = TenantCreationService()
            tenant, admin_user, domain = service.create_tenant(form.cleaned_data)

            # Stocker les infos en session pour la page de progression
            self.request.session['new_tenant_id'] = tenant.id
            self.request.session['new_tenant_name'] = tenant.name
            self.request.session['new_domain'] = domain.domain

            logger.info(
                f"Tenant provisioning started: {tenant.schema_name} "
                f"by {admin_user.email}"
            )

            messages.success(
                self.request,
                f"Centre {tenant.name} en cours de création..."
            )

            return super().form_valid(form)

        except IntegrityError as e:
            logger.warning(f"IntegrityError during tenant provisioning: {e}")
            messages.error(
                self.request,
                "Un centre avec ces informations existe déjà. "
                "Vérifiez l'email, le domaine ou le slug."
            )
            return self.form_invalid(form)

        except ValueError as e:
            # Erreurs de validation spécifiques (ex: données invalides)
            logger.error(f"ValueError during tenant provisioning: {e}")
            messages.error(
                self.request,
                f"Données invalides : {str(e)}"
            )
            return self.form_invalid(form)

        except Exception as e:
            # Log complet de l'erreur pour le debugging
            logger.exception(f"Unexpected error during tenant provisioning: {e}")
            messages.error(
                self.request,
                "Une erreur inattendue s'est produite. "
                "Notre équipe a été notifiée."
            )
            return self.form_invalid(form)


class TenantProvisionSuccessView(TemplateView):
    """
    Page de succès finale après création complète du tenant.
    """
    template_name = "tenants/provision_success.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['tenant_name'] = self.request.session.get('new_tenant_name')
        context['domain'] = self.request.session.get('new_domain')

        # Nettoyer la session
        for key in ['new_tenant_id', 'new_tenant_name', 'new_domain']:
            self.request.session.pop(key, None)

        return context


# Vues basées sur les classes, exposées comme fonctions
provision_tenant_view = TenantProvisionView.as_view()
provision_success_view = TenantProvisionSuccessView.as_view()
