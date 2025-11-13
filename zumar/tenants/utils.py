"""Utilitaires pour la gestion des tenants et des utilisateurs."""
from typing import Optional
from django.contrib.auth import get_user_model
from django.db import connection

from .models import Client, Domain

User = get_user_model()


def create_tenant_with_user(
    tenant_name: str,
    tenant_slug: str,
    domain_url: str,
    admin_email: str,
    admin_password: str,
    **tenant_kwargs
) -> tuple[Client, User]:
    """
    Crée un nouveau tenant avec un utilisateur administrateur.

    Args:
        tenant_name: Nom du centre d'imagerie
        tenant_slug: Slug pour le schéma (ex: "centre-paris")
        domain_url: Domaine du tenant (ex: "centre-paris.localhost")
        admin_email: Email de l'admin
        admin_password: Mot de passe de l'admin
        **tenant_kwargs: Arguments supplémentaires pour le modèle Client

    Returns:
        Tuple (tenant, user)

    Example:
        >>> tenant, user = create_tenant_with_user(
        ...     tenant_name="Centre Paris",
        ...     tenant_slug="centre-paris",
        ...     domain_url="centre-paris.localhost",
        ...     admin_email="admin@centre-paris.fr",
        ...     admin_password="SecurePass123!",
        ...     siret="12345678901234",
        ...     subscription_type="professional"
        ... )
    """
    # Créer le tenant
    tenant = Client(
        schema_name=tenant_slug,
        name=tenant_name,
        **tenant_kwargs
    )
    tenant.save()

    # Créer le domaine
    domain = Domain(
        domain=domain_url,
        tenant=tenant,
        is_primary=True
    )
    domain.save()

    # Créer l'utilisateur administrateur
    user = User.objects.create_user(
        email=admin_email,
        password=admin_password,
        is_staff=True,
        is_active=True
    )

    # Associer l'utilisateur au tenant
    tenant.add_user(user, is_staff=True, is_superuser=True)

    return tenant, user


def add_user_to_tenant(
    user: User,
    tenant: Client,
    is_staff: bool = False,
    is_superuser: bool = False
) -> None:
    """
    Ajoute un utilisateur existant à un tenant.

    Args:
        user: Instance de l'utilisateur
        tenant: Instance du tenant
        is_staff: Si l'utilisateur a les droits staff sur ce tenant
        is_superuser: Si l'utilisateur a les droits superuser sur ce tenant

    Example:
        >>> user = User.objects.get(email="doctor@example.com")
        >>> tenant = Client.objects.get(schema_name="centre-paris")
        >>> add_user_to_tenant(user, tenant, is_staff=True)
    """
    tenant.add_user(user, is_staff=is_staff, is_superuser=is_superuser)


def remove_user_from_tenant(user: User, tenant: Client) -> None:
    """
    Retire un utilisateur d'un tenant.

    Args:
        user: Instance de l'utilisateur
        tenant: Instance du tenant

    Example:
        >>> user = User.objects.get(email="doctor@example.com")
        >>> tenant = Client.objects.get(schema_name="centre-paris")
        >>> remove_user_from_tenant(user, tenant)
    """
    tenant.remove_user(user)


def get_user_tenants(user: User) -> list[Client]:
    """
    Récupère tous les tenants auxquels un utilisateur a accès.

    Args:
        user: Instance de l'utilisateur

    Returns:
        Liste des tenants actifs

    Example:
        >>> user = User.objects.get(email="doctor@example.com")
        >>> tenants = get_user_tenants(user)
        >>> for tenant in tenants:
        ...     print(tenant.name)
    """
    return list(user.tenants.filter(is_active=True))


def switch_to_tenant(tenant: Client) -> None:
    """
    Change le schéma de connexion pour un tenant spécifique.

    Utile pour les tâches administratives ou les commandes de management.

    Args:
        tenant: Instance du tenant

    Example:
        >>> tenant = Client.objects.get(schema_name="centre-paris")
        >>> switch_to_tenant(tenant)
        >>> # Toutes les requêtes suivantes seront sur le schéma du tenant
    """
    connection.set_tenant(tenant)


def switch_to_public() -> None:
    """
    Revient au schéma public.

    Example:
        >>> switch_to_public()
        >>> # Toutes les requêtes suivantes seront sur le schéma public
    """
    from django.conf import settings
    public_tenant = Client.objects.get(schema_name=settings.PUBLIC_SCHEMA_NAME)
    connection.set_tenant(public_tenant)
