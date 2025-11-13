"""Formulaires pour la gestion des tenants."""
from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password

from .models import Client, Domain
from zumar.users.models import User


class TenantProvisionForm(forms.Form):
    """
    Formulaire de création de tenant (centre d'imagerie).

    Collecte toutes les informations nécessaires pour créer :
    - Le tenant (centre)
    - Le domaine
    - L'utilisateur admin
    """

    # ============================================================================
    # INFORMATIONS CENTRE
    # ============================================================================
    centre_name = forms.CharField(
        label="Nom du centre",
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': "Ex: Centre d'Imagerie Paris 15",
        }),
        help_text="Nom d'affichage de votre centre",
    )

    centre_slug = forms.SlugField(
        label="Identifiant unique",
        max_length=50,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': "Ex: paris-15",
        }),
        help_text="Lettres minuscules, chiffres et tirets uniquement. Sera utilisé dans l'URL.",
    )

    # ============================================================================
    # INFORMATIONS LÉGALES
    # ============================================================================
    siret = forms.CharField(
        label="Numéro SIRET",
        max_length=14,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': "12345678901234",
        }),
        help_text="14 chiffres",
    )

    finess_number = forms.CharField(
        label="Numéro FINESS",
        max_length=9,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': "123456789",
        }),
        help_text="Numéro d'identification des établissements de santé",
    )

    legal_entity = forms.CharField(
        label="Entité légale",
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': "SAS IMAGERIE PARIS",
        }),
    )

    # ============================================================================
    # ADRESSE
    # ============================================================================
    address = forms.CharField(
        label="Adresse",
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 2,
            'placeholder': "123 Rue de la République",
        }),
        required=False,
    )

    postal_code = forms.CharField(
        label="Code postal",
        max_length=10,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': "75015",
        }),
    )

    city = forms.CharField(
        label="Ville",
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': "Paris",
        }),
    )

    phone = forms.CharField(
        label="Téléphone",
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': "+33 1 23 45 67 89",
        }),
    )

    email = forms.EmailField(
        label="Email du centre",
        required=False,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': "contact@centre-paris.fr",
        }),
        help_text="Email de contact du centre (différent de l'admin)",
    )

    # ============================================================================
    # DOMAINE
    # ============================================================================
    domain_name = forms.SlugField(
        label="Nom de domaine",
        max_length=50,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': "paris15",
        }),
        help_text=f"Votre centre sera accessible sur : <strong>votre-nom.{settings.TENANT_USERS_DOMAIN}</strong>",
    )

    # ============================================================================
    # UTILISATEUR ADMIN
    # ============================================================================
    admin_email = forms.EmailField(
        label="Email administrateur",
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': "admin@centre-paris.fr",
        }),
        help_text="Email du responsable du centre (servira de login)",
    )

    admin_first_name = forms.CharField(
        label="Prénom",
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': "Jean",
        }),
    )

    admin_last_name = forms.CharField(
        label="Nom",
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': "Dupont",
        }),
    )

    admin_password1 = forms.CharField(
        label="Mot de passe",
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
        }),
        help_text="Minimum 8 caractères",
    )

    admin_password2 = forms.CharField(
        label="Confirmer le mot de passe",
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
        }),
    )

    # ============================================================================
    # ABONNEMENT
    # ============================================================================
    subscription_type = forms.ChoiceField(
        label="Type d'abonnement",
        choices=[
            ('trial', 'Essai gratuit (30 jours)'),
            ('basic', 'Basique'),
            ('professional', 'Professionnel'),
            ('enterprise', 'Entreprise'),
        ],
        initial='trial',
        widget=forms.Select(attrs={
            'class': 'form-control',
        }),
    )

    # ============================================================================
    # VALIDATIONS
    # ============================================================================

    def clean_admin_email(self):
        """Vérifier que l'email admin n'existe pas déjà."""
        email = self.cleaned_data['admin_email']

        if User.objects.filter(email=email).exists():
            raise ValidationError(
                "Un utilisateur avec cet email existe déjà. "
                "Veuillez utiliser un autre email."
            )

        return email

    def clean_centre_slug(self):
        """Vérifier que le slug est unique."""
        slug = self.cleaned_data['centre_slug']
        schema_name = slug.replace('-', '_')

        # Vérifier que le schéma n'existe pas
        if Client.objects.filter(schema_name=schema_name).exists():
            raise ValidationError(
                "Ce nom est déjà utilisé. Veuillez en choisir un autre."
            )

        # Vérifier que le slug n'existe pas non plus
        if Client.objects.filter(slug=slug).exists():
            raise ValidationError(
                "Ce nom est déjà utilisé. Veuillez en choisir un autre."
            )

        return slug

    def clean_domain_name(self):
        """Vérifier que le domaine est valide et unique."""
        domain_name = self.cleaned_data['domain_name']

        # Validation format : lettres, chiffres et tirets uniquement
        if not domain_name.replace('-', '').isalnum():
            raise ValidationError(
                "Le nom de domaine ne doit contenir que des lettres, "
                "des chiffres et des tirets."
            )

        # Construire le domaine complet
        base_domain = settings.TENANT_USERS_DOMAIN
        full_domain = f"{domain_name}.{base_domain}"

        # Vérifier unicité
        if Domain.objects.filter(domain=full_domain).exists():
            raise ValidationError(
                f"Le domaine {full_domain} est déjà utilisé. "
                "Veuillez en choisir un autre."
            )

        return domain_name

    def clean_siret(self):
        """Valider le format SIRET."""
        siret = self.cleaned_data.get('siret', '').strip()

        if not siret:
            return siret

        # Supprimer les espaces
        siret = siret.replace(' ', '')

        # Vérifier 14 chiffres
        if not siret.isdigit() or len(siret) != 14:
            raise ValidationError(
                "Le numéro SIRET doit contenir exactement 14 chiffres."
            )

        return siret

    def clean_finess_number(self):
        """Valider le format FINESS."""
        finess = self.cleaned_data.get('finess_number', '').strip()

        if not finess:
            return finess

        # Supprimer les espaces
        finess = finess.replace(' ', '')

        # Vérifier 9 chiffres
        if not finess.isdigit() or len(finess) != 9:
            raise ValidationError(
                "Le numéro FINESS doit contenir exactement 9 chiffres."
            )

        return finess

    def clean(self):
        """Validations globales."""
        cleaned_data = super().clean()

        # Vérifier que les mots de passe correspondent
        password1 = cleaned_data.get('admin_password1')
        password2 = cleaned_data.get('admin_password2')

        if password1 and password2 and password1 != password2:
            raise ValidationError({
                'admin_password2': "Les mots de passe ne correspondent pas."
            })

        # Valider la force du mot de passe
        if password1:
            try:
                validate_password(password1)
            except ValidationError as e:
                raise ValidationError({
                    'admin_password1': e.messages
                })

        return cleaned_data
