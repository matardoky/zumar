from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_GET
from django.views.generic import DetailView
from django.views.generic import RedirectView
from django.views.generic import UpdateView

from .models import User


class UserDetailView(LoginRequiredMixin, DetailView):
    model = User
    slug_field = "id"
    slug_url_kwarg = "id"


user_detail_view = UserDetailView.as_view()


class UserUpdateView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = User
    fields = ["name", "phone_number", "speciality"]
    success_message = _("Information successfully updated")

    def get_success_url(self) -> str:
        assert self.request.user.is_authenticated  # type guard
        return self.request.user.get_absolute_url()

    def get_object(self, queryset: QuerySet | None=None) -> User:
        assert self.request.user.is_authenticated  # type guard
        return self.request.user


user_update_view = UserUpdateView.as_view()


class UserRedirectView(LoginRequiredMixin, RedirectView):
    permanent = False

    def get_redirect_url(self) -> str:
        return reverse("users:detail", kwargs={"pk": self.request.user.pk})


user_redirect_view = UserRedirectView.as_view()


# ==============================================================================
# AUTH CALLBACK - Authentification cross-domain avec session tokens
# ==============================================================================


@require_GET
def auth_callback(request: HttpRequest) -> HttpResponse:
    """
    Vue de callback qui utilise allauth pour authentifier l'utilisateur
    avec le session token provenant du domaine public.

    URL : https://client1.monsite.com/auth/callback/?session_token=<token>
    """
    import logging
    from allauth.account.utils import perform_login
    from django.conf import settings
    from django.contrib import messages
    from django.contrib.sessions.models import Session
    from django.utils import timezone
    from django_tenants.utils import schema_context

    logger = logging.getLogger(__name__)
    session_token = request.GET.get("session_token")

    if not session_token:
        messages.error(request, "Token de session manquant.")
        return redirect("account_login")

    try:
        # Récupérer la session Django à partir du token dans le schéma public
        with schema_context("public"):
            session = Session.objects.get(session_key=session_token)

            # Vérifier que la session n'est pas expirée
            if session.expire_date < timezone.now():
                logger.warning("Authentication attempt with expired session token")
                messages.error(request, "Votre session a expiré. Veuillez vous reconnecter.")
                return redirect("account_login")

            # Décoder les données de session
            session_data = session.get_decoded()

        user_id = session_data.get("_auth_user_id")
        backend_path = session_data.get("_auth_user_backend")

        if not user_id:
            logger.error("Authentication attempt with invalid session data (no user_id)")
            messages.error(request, "Session invalide.")
            return redirect("account_login")

        # Récupérer l'utilisateur
        user = User.objects.get(id=user_id)

        # Vérifier l'accès au tenant actuel
        current_tenant = request.tenant
        has_access = user.tenants.filter(id=current_tenant.id).exists()

        if not has_access:
            logger.error(
                f"Unauthorized tenant access attempt: user_id={user.id}, "
                f"tenant_id={current_tenant.id}"
            )
            messages.error(request, "Accès refusé à cet espace.")
            return redirect("account_login")

        # ⭐ Copier les données de session importantes sur ce domaine
        # Cela permet de préserver l'état d'authentification allauth
        for key, value in session_data.items():
            # Copier toutes les clés liées à l'authentification
            if key.startswith("_auth") or key.startswith("account"):
                request.session[key] = value

        # Définir le backend
        if backend_path:
            user.backend = backend_path
        else:
            user.backend = settings.AUTHENTICATION_BACKENDS[0]

        # Message de bienvenue (avant perform_login pour qu'il soit dans la session)
        messages.success(request, f"Bienvenue sur {current_tenant.name} !")

        logger.info(
            f"User {user.id} successfully authenticated to "
            f"tenant {current_tenant.id} via session token using allauth"
        )

        # ⭐ Utiliser perform_login d'allauth au lieu de django.contrib.auth.login
        # Cette fonction gère :
        # - Les signaux allauth (user_logged_in)
        # - L'historique de connexion
        # - La compatibilité avec 2FA
        # - Les redirections personnalisées
        # Elle retourne une HttpResponseRedirect
        return perform_login(
            request,
            user,
            email_verification="none",  # Déjà vérifiée sur le domaine public
        )

    except Session.DoesNotExist:
        logger.error("Authentication failed: session token not found or expired")
        messages.error(request, "Session introuvable ou expirée.")
        return redirect("account_login")

    except User.DoesNotExist:
        logger.error("Authentication failed: user not found for session")
        messages.error(request, "Utilisateur introuvable.")
        return redirect("account_login")

    except Exception as e:
        logger.exception("Unexpected error in cross-domain authentication callback")
        messages.error(request, "Une erreur s'est produite.")
        return redirect("account_login")
