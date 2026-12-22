from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.urls import reverse

# Page d'accueil de chaque rôle (noms des URL)
ACCUEIL_PAR_ROLE = {
    'admin': 'admin:index',
    'centre': 'centre_tableau',
    'donneur': 'donneur_accueil',
}


def role(utilisateur):
    """Retourne 'admin', 'centre', 'donneur' ou None (visiteur ou compte sans rôle)."""
    if not utilisateur.is_authenticated:
        return None
    if utilisateur.is_staff:
        return 'admin'
    if getattr(utilisateur, 'agent_centre', None) is not None:
        return 'centre'
    if getattr(utilisateur, 'donneur', None) is not None:
        return 'donneur'
    return None


def url_accueil(utilisateur):
    """Adresse de la page d'accueil du rôle de l'utilisateur."""
    return reverse(ACCUEIL_PAR_ROLE.get(role(utilisateur), 'accueil'))


def role_requis(nom_role):
    """Fabrique un décorateur qui réserve une vue à un rôle."""
    def decorateur(vue):
        @wraps(vue)
        def enveloppe(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path(), 'connexion')
            if role(request.user) != nom_role:
                raise PermissionDenied
            return vue(request, *args, **kwargs)
        return enveloppe
    return decorateur


donneur_requis = role_requis('donneur')
centre_requis = role_requis('centre')