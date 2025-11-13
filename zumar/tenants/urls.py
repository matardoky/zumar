"""URLs pour la gestion des tenants."""
from django.urls import path

from .views import (
    list_centres_view,
    select_tenant_view,
    provision_tenant_view,
    provision_success_view,
)

app_name = "tenants"
urlpatterns = [
    # Page marketing/découverte (optionnelle)
    path("list/", list_centres_view, name="list_centres"),

    # Sélection pour utilisateurs multi-tenants (appelée automatiquement)
    path("select/", select_tenant_view, name="select_tenant"),

    # Provisioning / Création de tenant
    path("provision/", provision_tenant_view, name="provision_tenant"),
    path("provision/success/", provision_success_view, name="provision_success"),
]

# API URLs (à inclure dans le router principal ou ici)
api_urlpatterns = [
]
