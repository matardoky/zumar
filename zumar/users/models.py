
from typing import ClassVar

from django.db import models
from django.db.models import CharField
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from tenant_users.tenants.models import UserProfile

from .managers import UserManager


class User(UserProfile):
    """
    Custom user model for zumar with multi-tenant support.

    Hérite de UserProfile (django-tenant-users) qui fournit :
    - email (unique, utilisé comme USERNAME_FIELD)
    - is_active
    - is_verified
    - tenants (ManyToManyField)

    Utilise django-allauth pour :
    - Authentification (login/logout)
    - Vérification d'email
    - Gestion des mots de passe
    - MFA/2FA

    Ajoute des champs spécifiques au domaine médical.
    """

    # Informations utilisateur
    name = CharField(
        _("Name of User"),
        blank=True,
        max_length=255,
        help_text="Nom complet de l'utilisateur"
    )

    # Informations médicales spécifiques
    rpps_number = models.CharField(
        max_length=11,
        blank=True,
        verbose_name="Numéro RPPS",
        help_text="Répertoire Partagé des Professionnels de Santé"
    )
    speciality = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Spécialité médicale"
    )
    phone_number = models.CharField(
        max_length=20,
        blank=True,
        verbose_name="Téléphone"
    )

    objects: ClassVar[UserManager] = UserManager()

    class Meta:
        verbose_name = "Utilisateur"
        verbose_name_plural = "Utilisateurs"

    def get_absolute_url(self) -> str:
        """Get URL for user's detail view.

        Returns:
            str: URL for user detail.

        """
        return reverse("users:detail", kwargs={"pk": self.id})
