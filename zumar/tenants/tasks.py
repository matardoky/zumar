"""Tâches asynchrones Celery pour la gestion des tenants."""
import logging
import textwrap
from celery import shared_task, chain
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from django_tenants.utils import tenant_context
from django.core.management import call_command

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3)
def initialize_tenant_async(self, tenant_id: int, admin_user_id: int, domain_id: int):
    """
    Tâche principale d'initialisation du tenant.

    Orchestre toutes les sous-tâches en séquence.
    """
    try:
        from .models import Client, Domain
        from zumar.users.models import User

        logger.info(
            f"[CELERY] Task initialize_tenant_async started: "
            f"task_id={self.request.id}, tenant_id={tenant_id}, "
            f"admin_user_id={admin_user_id}, domain_id={domain_id}"
        )

        tenant = Client.objects.get(id=tenant_id)
        admin_user = User.objects.get(id=admin_user_id)
        domain = Domain.objects.get(id=domain_id)

        logger.info(
            f"[CELERY] Starting tenant initialization workflow: "
            f"schema={tenant.schema_name}, owner={admin_user.email}, "
            f"domain={domain.domain}"
        )

        # Exécuter les tâches en séquence
        workflow = chain(
            create_tenant_schema.si(tenant_id),
            initialize_tenant_data.si(tenant_id),
            send_welcome_emails.si(tenant_id, admin_user_id, domain_id),
            notify_internal_team.si(tenant_id, admin_user_id),
        )

        result = workflow.apply_async()

        logger.info(
            f"[CELERY] Tenant initialization workflow queued: "
            f"schema={tenant.schema_name}, workflow_id={result.id}"
        )

    except Exception as exc:
        logger.error(
            f"[CELERY] Error in initialize_tenant_async for tenant_id={tenant_id}: "
            f"{exc}, retry_count={self.request.retries}"
        )
        raise self.retry(exc=exc, countdown=60)


@shared_task(bind=True, max_retries=3)
def create_tenant_schema(self, tenant_id: int):
    """
    Crée le schéma PostgreSQL et applique les migrations.

    Cette tâche peut prendre plusieurs secondes.
    """
    import time
    start_time = time.time()

    try:
        from .models import Client

        logger.info(
            f"[CELERY] Task create_tenant_schema started: "
            f"task_id={self.request.id}, tenant_id={tenant_id}"
        )

        tenant = Client.objects.get(id=tenant_id)
        logger.info(f"[SCHEMA] Creating PostgreSQL schema: {tenant.schema_name}")

        # Créer le schéma de manière sécurisée
        from django.db import connection
        from psycopg import sql

        logger.debug(f"[SCHEMA] Executing CREATE SCHEMA for {tenant.schema_name}")
        with connection.cursor() as cursor:
            # Utiliser sql.Identifier pour éviter les injections SQL
            cursor.execute(
                sql.SQL('CREATE SCHEMA IF NOT EXISTS {}').format(
                    sql.Identifier(tenant.schema_name)
                )
            )
        logger.debug(f"[SCHEMA] Schema {tenant.schema_name} created in PostgreSQL")

        # Appliquer les migrations
        logger.info(
            f"[SCHEMA] Running migrations for schema {tenant.schema_name}"
        )
        migration_start = time.time()

        call_command(
            'migrate_schemas',
            schema_name=tenant.schema_name,
            interactive=False,
        )

        migration_time = time.time() - migration_start
        logger.info(
            f"[SCHEMA] Migrations completed for {tenant.schema_name} "
            f"in {migration_time:.2f}s"
        )

        # Marquer le tenant comme actif
        # Utiliser update() pour éviter de déclencher save() qui pourrait recréer le schéma
        logger.debug(f"[SCHEMA] Marking tenant {tenant.schema_name} as active")
        Client.objects.filter(id=tenant_id).update(is_active=True)

        total_time = time.time() - start_time
        logger.info(
            f"[SCHEMA] Schema creation completed successfully: "
            f"{tenant.schema_name} in {total_time:.2f}s"
        )

        return {"status": "success", "tenant_id": tenant_id, "duration": total_time}

    except Exception as exc:
        logger.error(
            f"[SCHEMA] Error creating schema for tenant_id={tenant_id}: "
            f"{exc}, retry_count={self.request.retries}"
        )
        raise self.retry(exc=exc, countdown=120)


@shared_task
def initialize_tenant_data(tenant_id: int):
    """
    Initialise les données par défaut dans le schéma du tenant.
    """
    try:
        from .models import Client

        logger.info(
            f"[DATA] Task initialize_tenant_data started: tenant_id={tenant_id}"
        )

        tenant = Client.objects.get(id=tenant_id)
        logger.info(f"[DATA] Initializing data for tenant: {tenant.schema_name}")

        with tenant_context(tenant):
            # Créer des données initiales si nécessaire
            # Ex: paramètres par défaut, templates, etc.
            logger.debug(
                f"[DATA] Inside tenant context for schema {tenant.schema_name}"
            )
            # TODO: Ajouter création de données initiales ici
            pass

        logger.info(
            f"[DATA] Data initialization completed for tenant: {tenant.schema_name}"
        )

        return {"status": "success", "tenant_id": tenant_id}

    except Exception as exc:
        logger.error(
            f"[DATA] Error initializing data for tenant_id={tenant_id}: {exc}"
        )
        return {"status": "error", "error": str(exc)}


@shared_task(bind=True, max_retries=3)
def send_welcome_emails(self, tenant_id: int, admin_user_id: int, domain_id: int):
    """
    Envoie les emails de bienvenue.
    """
    try:
        from .models import Client, Domain
        from zumar.users.models import User

        logger.info(
            f"[EMAIL] Task send_welcome_emails started: "
            f"task_id={self.request.id}, tenant_id={tenant_id}, "
            f"admin_user_id={admin_user_id}, domain_id={domain_id}"
        )

        tenant = Client.objects.get(id=tenant_id)
        admin_user = User.objects.get(id=admin_user_id)
        domain = Domain.objects.get(id=domain_id)

        logger.info(
            f"[EMAIL] Preparing welcome email for tenant: {tenant.schema_name}, "
            f"recipient: {admin_user.email}"
        )

        # Context pour le template
        protocol = "https" if not settings.DEBUG else "http"
        port = ":3000" if settings.DEBUG else "" # Ajouter le port pour le debug
        context = {
            'tenant': tenant,
            'user': admin_user,
            'domain': domain,
            'login_url': f"{protocol}://{domain.domain}{port}/accounts/login/",
        }

        # Email HTML (si le template existe)
        try:
            logger.debug(f"[EMAIL] Rendering HTML template for {admin_user.email}")
            html_message = render_to_string('emails/tenant_welcome_admin.html', context)
            logger.debug(f"[EMAIL] HTML template rendered successfully")
        except Exception as e:
            logger.warning(f"[EMAIL] Failed to render HTML template: {e}, using text only")
            html_message = None

        # Email texte simple
        text_message = textwrap.dedent(f"""
            Bienvenue sur {tenant.name} !

            Votre centre d'imagerie médicale est maintenant prêt à l'emploi.

            Vous pouvez vous connecter à l'adresse suivante :
            {context['login_url']}

            Email : {admin_user.email}

            Cordialement,
            L'équipe Imagerie Médicale
        """).strip()

        # Envoyer l'email
        logger.debug(
            f"[EMAIL] Sending email to {admin_user.email} "
            f"from {settings.DEFAULT_FROM_EMAIL}"
        )

        send_mail(
            subject=f"Bienvenue sur {tenant.name} - Votre centre est prêt !",
            message=text_message,
            html_message=html_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[admin_user.email],
            fail_silently=False,
        )

        logger.info(
            f"[EMAIL] Welcome email sent successfully to: {admin_user.email} "
            f"for tenant: {tenant.schema_name}"
        )

        return {"status": "success", "email_sent": admin_user.email}

    except Exception as exc:
        logger.error(
            f"[EMAIL] Error sending welcome email for tenant_id={tenant_id}: "
            f"{exc}, retry_count={self.request.retries}"
        )
        raise self.retry(exc=exc, countdown=300)


@shared_task
def notify_internal_team(tenant_id: int, admin_user_id: int):
    """
    Notifie l'équipe interne de la création d'un nouveau tenant.
    """
    try:
        from .models import Client
        from zumar.users.models import User

        logger.info(
            f"[NOTIFY] Task notify_internal_team started: "
            f"tenant_id={tenant_id}, admin_user_id={admin_user_id}"
        )

        tenant = Client.objects.get(id=tenant_id)
        admin_user = User.objects.get(id=admin_user_id)

        logger.info(
            f"[NOTIFY] Preparing internal notification for tenant: "
            f"{tenant.schema_name}, owner: {admin_user.email}"
        )

        # Email interne - uniquement si des admins sont configurés
        if settings.ADMINS:
            recipient_list = [admin[1] for admin in settings.ADMINS]
            logger.debug(
                f"[NOTIFY] Sending internal notification to {len(recipient_list)} admins"
            )

            message = textwrap.dedent(f"""
                Nouveau centre créé !

                Tenant: {tenant.name}
                Schema: {tenant.schema_name}
                Owner: {admin_user.email}
                Type: {tenant.subscription_type}
                SIRET: {tenant.siret}
                City: {tenant.city}
            """).strip()

            send_mail(
                subject=f"🎉 Nouveau centre créé : {tenant.name}",
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=recipient_list,
                fail_silently=True,
            )

            logger.info(
                f"[NOTIFY] Internal notification sent for tenant: {tenant.schema_name}"
            )
        else:
            logger.warning(
                "[NOTIFY] No ADMINS configured, skipping internal notification email"
            )

        logger.info(
            f"[NOTIFY] Task completed successfully for tenant: {tenant.schema_name}"
        )

        return {"status": "success"}

    except Exception as exc:
        logger.error(
            f"[NOTIFY] Error notifying internal team for tenant_id={tenant_id}: {exc}"
        )
        return {"status": "error", "error": str(exc)}
