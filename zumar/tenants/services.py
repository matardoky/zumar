"""Services pour la gestion des tenants."""
import logging
from datetime import date, timedelta
from typing import Tuple

from django.conf import settings
from django.db import transaction
from django.contrib.auth import get_user_model

from .models import Client, Domain

User = get_user_model()
logger = logging.getLogger(__name__)


class TenantCreationService:
    """
    Service de création de tenant avec toutes ses dépendances.

    Crée en une transaction atomique :
    - L'utilisateur admin
    - Le tenant (centre)
    - Le domaine
    - Les permissions admin

    Puis déclenche les tâches asynchrones Celery pour :
    - Création du schéma PostgreSQL
    - Initialisation des données
    - Envoi des emails
    """

    def create_tenant(self, form_data: dict) -> Tuple[Client, User, Domain]:
        """
        Crée un tenant complet avec user admin et domaine.

        Cette méthode est RAPIDE (~200-500ms) car elle ne crée pas
        le schéma PostgreSQL immédiatement. Les tâches lourdes sont
        déléguées à Celery.

        Args:
            form_data: Données validées du formulaire

        Returns:
            tuple: (tenant, admin_user, domain)

        Raises:
            ValidationError: Si données invalides
            IntegrityError: Si conflit (email/domain existant)
        """
        centre_name = form_data.get('centre_name')
        admin_email = form_data.get('admin_email')

        logger.info(
            f"Starting tenant creation process for '{centre_name}' "
            f"with admin {admin_email}"
        )

        try:
            with transaction.atomic():
                # 1. Créer l'utilisateur admin
                logger.debug(f"Step 1/4: Creating admin user {admin_email}")
                admin_user = self._create_admin_user(form_data)
                logger.info(f"Admin user created: {admin_user.id} - {admin_user.email}")

                # 2. Créer le tenant (SANS schéma PostgreSQL pour l'instant)
                logger.debug(f"Step 2/4: Creating tenant '{centre_name}'")
                tenant = self._create_tenant(form_data, owner=admin_user)
                logger.info(
                    f"Tenant created: {tenant.id} - {tenant.schema_name} "
                    f"(schema creation deferred)"
                )

                # 3. Créer le domaine
                logger.debug(f"Step 3/4: Creating domain for tenant")
                domain = self._create_domain(form_data, tenant=tenant)
                logger.info(f"Domain created: {domain.domain} (primary)")

                # 4. Assigner les permissions admin au tenant
                logger.debug(f"Step 4/4: Assigning admin permissions")
                self._assign_admin_permissions(tenant, admin_user)
                logger.info(
                    f"Admin permissions assigned to {admin_user.email} "
                    f"on tenant {tenant.schema_name}"
                )

            logger.info(
                f"Tenant creation transaction committed successfully for "
                f"{tenant.schema_name}"
            )

            # 5. Déclencher les tâches asynchrones APRÈS la transaction
            # Pour éviter que Celery démarre avant le commit
            logger.debug("Scheduling async tasks via transaction.on_commit")
            transaction.on_commit(
                lambda: self._trigger_async_tasks(tenant, admin_user, domain)
            )

            logger.info(
                f"Tenant provisioning completed (sync part): "
                f"tenant_id={tenant.id}, schema={tenant.schema_name}, "
                f"domain={domain.domain}"
            )

            return tenant, admin_user, domain

        except Exception as e:
            logger.exception(
                f"Failed to create tenant '{centre_name}' for {admin_email}: {e}"
            )
            raise

    def _create_admin_user(self, data: dict) -> User:
        """
        Crée l'utilisateur administrateur du tenant.

        L'email est automatiquement vérifié pour simplifier l'onboarding.
        """
        from allauth.account.models import EmailAddress

        admin_email = data['admin_email']
        full_name = f"{data['admin_first_name']} {data['admin_last_name']}"

        logger.debug(f"Creating user with email={admin_email}, name={full_name}")

        # Créer l'utilisateur avec UserProfile (tenant_users)
        user = User.objects.create_user(
            email=admin_email,
            password=data['admin_password1'],
            name=full_name,
        )
        logger.debug(f"User object created with id={user.id}")

        # Vérifier l'email automatiquement via la méthode recommandée d'allauth
        # add_email() gère automatiquement la création et la vérification
        logger.debug(f"Adding and verifying email address for user {user.id}")
        EmailAddress.objects.add_email(
            request=None,  # Pas de request dans le contexte du service
            user=user,
            email=user.email,
            confirm=False,  # Ne pas envoyer d'email de confirmation
            signup=True,    # Marquer comme signup pour activer auto-vérification
        )
        logger.debug(f"Email {admin_email} verified and set as primary")

        return user

    def _create_tenant(self, data: dict, owner: User) -> Client:
        """
        Crée le tenant (centre d'imagerie) SANS le schéma PostgreSQL.

        Le schéma sera créé par la tâche Celery `create_tenant_schema`.
        """
        # Convertir le slug en schema_name (remplacer - par _)
        schema_name = data['centre_slug'].replace('-', '_')

        logger.debug(
            f"Creating tenant object: name={data['centre_name']}, "
            f"schema_name={schema_name}, slug={data['centre_slug']}, "
            f"owner={owner.email}"
        )

        tenant = Client(
            # Identifiants
            schema_name=schema_name,
            slug=data['centre_slug'],
            name=data['centre_name'],
            owner=owner,

            # Données légales
            siret=data.get('siret', ''),
            finess_number=data.get('finess_number', ''),
            legal_entity=data.get('legal_entity', ''),

            # Contact
            address=data.get('address', ''),
            postal_code=data.get('postal_code', ''),
            city=data.get('city', ''),
            phone=data.get('phone', ''),
            email=data.get('email', ''),

            # Abonnement
            subscription_type=data['subscription_type'],
            paid_until=self._calculate_trial_end_date(),
            is_active=False,  # ⚠️ Sera mis à True après création du schéma
        )

        logger.debug(f"Saving tenant with skip_schema_creation=True")
        # Sauvegarder SANS créer le schéma PostgreSQL
        # Le schéma sera créé par la tâche Celery
        tenant.save(skip_schema_creation=True)
        logger.debug(f"Tenant saved with id={tenant.id}, is_active=False")

        return tenant

    def _create_domain(self, data: dict, tenant: Client) -> Domain:
        """
        Crée le domaine du tenant.

        Format: {domain_name}.{TENANT_USERS_DOMAIN}
        Exemple: paris15.imagerie-medicale.fr
        """
        domain_name = data['domain_name']
        base_domain = settings.TENANT_USERS_DOMAIN

        # Construire le domaine complet
        full_domain = f"{domain_name}.{base_domain}"

        logger.debug(
            f"Creating domain: {full_domain} for tenant {tenant.schema_name}"
        )

        domain = Domain.objects.create(
            tenant=tenant,
            domain=full_domain,
            is_primary=True,
        )

        logger.debug(f"Domain created with id={domain.id}, is_primary=True")

        return domain

    def _assign_admin_permissions(self, tenant: Client, user: User) -> None:
        """
        Assigne les permissions administrateur au tenant.

        L'objet UserTenantPermissions est déjà créé par le `create_user`.
        Ici, on associe l'utilisateur au tenant et on met à jour les permissions.
        """
        from tenant_users.permissions.models import UserTenantPermissions

        logger.debug(
            f"Adding user {user.email} to tenant {tenant.schema_name} "
            f"with is_staff=True, is_superuser=True"
        )
        # Associe l'utilisateur au tenant (la relation est sur le modèle User)
        user.tenants.add(tenant)

        # Met à jour les permissions. L'objet `UserTenantPermissions` est créé
        # automatiquement par le manager de `tenant-users` lors de la création de l'utilisateur.
        permissions = UserTenantPermissions.objects.get(profile=user)
        permissions.is_staff = True
        permissions.is_superuser = True
        permissions.save()

        logger.debug(f"User {user.email} added to tenant with admin permissions")

    def _calculate_trial_end_date(self) -> date:
        """
        Calcule la date de fin de période d'essai.

        Par défaut : 30 jours à partir d'aujourd'hui.
        """
        return date.today() + timedelta(days=30)

    def _trigger_async_tasks(self, tenant: Client, admin_user: User, domain: Domain) -> None:
        """
        Déclenche les tâches asynchrones Celery.

        Les tâches sont exécutées en arrière-plan pour ne pas bloquer
        la réponse à l'utilisateur.
        """
        from .tasks import initialize_tenant_async

        logger.info(
            f"Triggering async tasks for tenant {tenant.schema_name}: "
            f"tenant_id={tenant.id}, admin_user_id={admin_user.id}, "
            f"domain_id={domain.id}"
        )

        # Lancer la tâche principale qui orchestrera les autres
        task = initialize_tenant_async.delay(
            tenant_id=tenant.id,
            admin_user_id=admin_user.id,
            domain_id=domain.id,
        )

        logger.info(
            f"Celery task queued: task_id={task.id}, "
            f"tenant={tenant.schema_name}"
        )
