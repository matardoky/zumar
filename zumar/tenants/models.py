"""Modèles de gestion des tenants (centres d'imagerie)."""
from django.db import models
from django.utils.translation import gettext_lazy as _
from django_tenants.models import DomainMixin
from tenant_users.tenants.models import TenantBase


class Client(TenantBase):
    """
    Centre d'imagerie médicale (tenant).

    Hérite de TenantBase (django-tenant-users) qui fournit :
    - schema_name : Nom du schéma PostgreSQL
    - slug : URL-friendly name
    - owner : Propriétaire du tenant (ForeignKey vers User)
    - created : Date/heure de création
    - modified : Date/heure de dernière modification

    Chaque centre a son propre schéma PostgreSQL isolé.
    """
    name = models.CharField(
        max_length=100,
        verbose_name=_("Nom du centre"),
        help_text=_("Nom d'affichage du centre")
    )
    
    # Données légales
    siret = models.CharField(
        max_length=14,
        blank=True,
        verbose_name=_("SIRET")
    )
    finess_number = models.CharField(
        max_length=9,
        blank=True,
        verbose_name=_("Numéro FINESS"),
        help_text=_("Fichier National des Établissements Sanitaires et Sociaux")
    )
    legal_entity = models.CharField(
        max_length=200,
        blank=True,
        verbose_name=_("Entité légale")
    )
    
    # Contact
    address = models.TextField(blank=True, verbose_name=_("Adresse"))
    postal_code = models.CharField(max_length=10, blank=True, verbose_name=_("Code postal"))
    city = models.CharField(max_length=100, blank=True, verbose_name=_("Ville"))
    phone = models.CharField(max_length=20, blank=True, verbose_name=_("Téléphone"))
    email = models.EmailField(blank=True, verbose_name=_("Email"))
    
    # Abonnement
    subscription_type = models.CharField(
        max_length=20,
        choices=[
            ("trial", _("Essai")),
            ("basic", _("Basique")),
            ("professional", _("Professionnel")),
            ("enterprise", _("Entreprise")),
        ],
        default="trial",
        verbose_name=_("Type d'abonnement")
    )
    paid_until = models.DateField(
        null=True,
        blank=True,
        verbose_name=_("Payé jusqu'au")
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Actif")
    )
    
    # Paramètres de sécurité
    enforce_mfa = models.BooleanField(
        default=True,
        verbose_name=_("MFA obligatoire"),
        help_text=_("Tous les utilisateurs doivent activer le MFA")
    )
    session_timeout_minutes = models.IntegerField(
        default=30,
        verbose_name=_("Timeout de session (minutes)"),
        help_text=_("Durée d'inactivité avant déconnexion automatique")
    )
    max_failed_login_attempts = models.IntegerField(
        default=5,
        verbose_name=_("Tentatives de connexion maximales")
    )
    
    # Configuration PostgreSQL (CRITIQUE)
    auto_create_schema = True
    auto_drop_schema = False  # ⚠️ JAMAIS True en production

    class Meta:
        verbose_name = _("Centre d'imagerie")
        verbose_name_plural = _("Centres d'imagerie")

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        """
        Surcharge pour gérer la création asynchrone du schéma.

        Si skip_schema_creation=True est passé en kwargs, on ne crée pas
        le schéma PostgreSQL immédiatement (utilisé par le provisioning).
        """
        skip_schema = kwargs.pop('skip_schema_creation', False)

        if skip_schema:
            # Désactiver temporairement la création automatique
            original_value = self.auto_create_schema
            self.__class__.auto_create_schema = False
            try:
                super().save(*args, **kwargs)
            finally:
                # Restaurer la valeur originale
                self.__class__.auto_create_schema = original_value
        else:
            super().save(*args, **kwargs)
    
    def get_active_users_count(self):
        """Retourne le nombre d'utilisateurs actifs de ce tenant."""
        return self.users.filter(is_active=True).count()


class Domain(DomainMixin):
    """
    Domaine pour routage des tenants.
    Associe un domaine/sous-domaine à un tenant.
    """
    
    class Meta:
        verbose_name = _("Domaine")
        verbose_name_plural = _("Domaines")
    
    def __str__(self):
        return self.domain