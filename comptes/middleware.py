from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse


class MotDePasseTemporaireMiddleware:
    """Oblige un donneur à changer son mot de passe temporaire avant tout le reste."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        utilisateur = request.user
        if utilisateur.is_authenticated and not utilisateur.is_staff:
            donneur = getattr(utilisateur, 'donneur', None)
            if donneur is not None and donneur.mot_de_passe_temporaire:
                autorisees = (reverse('changer_mot_de_passe'), reverse('deconnexion'))
                if (request.path not in autorisees
                        and not request.path.startswith(settings.STATIC_URL)):
                    return redirect('changer_mot_de_passe')
        return self.get_response(request)