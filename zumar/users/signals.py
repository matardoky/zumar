"""Signaux pour la gestion des utilisateurs multi-tenant."""
import logging
from allauth.account.signals import user_logged_out
from django.contrib.sessions.models import Session
from django.dispatch import receiver
from django_tenants.utils import schema_context

logger = logging.getLogger(__name__)


@receiver(user_logged_out)
def cleanup_all_user_sessions(sender, request, user, **kwargs):
    """
    Nettoyer toutes les sessions de l'utilisateur lors de la déconnexion.

    Ce signal est déclenché par allauth lors du logout et garantit que
    l'utilisateur est déconnecté de TOUS les domaines (public + tenants).

    Args:
        sender: La classe qui envoie le signal
        request: HttpRequest de la requête de logout
        user: L'utilisateur qui se déconnecte
        **kwargs: Arguments supplémentaires du signal

    Flux:
    1. Signal déclenché par allauth lors du logout
    2. Récupérer tous les tenants de l'utilisateur
    3. Parcourir les sessions dans chaque schéma (public + tenants)
    4. Supprimer celles appartenant à cet user
    5. Logger le nombre de sessions supprimées
    """
    if not user:
        return

    user_id = str(user.id)
    sessions_deleted = 0

    try:
        # Liste des schémas à nettoyer : public + tous les tenants de l'user
        from zumar.tenants.models import Client

        schemas_to_clean = ["public"]

        # Ajouter les schémas de tous les tenants de l'utilisateur
        user_tenants = user.tenants.all()
        for tenant in user_tenants:
            schemas_to_clean.append(tenant.schema_name)

        # Parcourir chaque schéma et supprimer les sessions
        for schema_name in schemas_to_clean:
            with schema_context(schema_name):
                for session in Session.objects.all():
                    try:
                        session_data = session.get_decoded()
                        # Vérifier si cette session appartient à notre user
                        if session_data.get("_auth_user_id") == user_id:
                            session.delete()
                            sessions_deleted += 1
                    except Exception as e:
                        # Si decode échoue, ignorer cette session
                        logger.warning(
                            f"Failed to decode session in schema {schema_name} during logout cleanup"
                        )
                        continue

        logger.info(
            f"Global logout: User {user.email} (ID: {user_id}) "
            f"déconnecté de {sessions_deleted} session(s) "
            f"sur {len(schemas_to_clean)} schéma(s)"
        )

    except Exception as e:
        logger.error(
            f"Erreur lors du nettoyage des sessions pour user {user_id}: {e}",
            exc_info=True,
        )
