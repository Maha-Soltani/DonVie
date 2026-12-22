from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.shortcuts import redirect

from .roles import role, url_accueil

MAX_ECHECS = 5               # tentatives échouées autorisées
DUREE_BLOCAGE = 15 * 60      # blocage de 15 minutes (en secondes)


def _cle(request, identifiant):
    """Clé de comptage : un compteur par identifiant et par adresse IP."""
    adresse = request.META.get('REMOTE_ADDR', '')
    return f'echecs-connexion:{identifiant.strip().lower()}:{adresse}'


PROFILS = ('donneur', 'centre', 'admin')
LIBELLES_PROFILS = {'donneur': 'Donneur', 'centre': 'Centre', 'admin': 'Administrateur'}


class ConnexionView(LoginView):
    """Connexion avec un bouton par profil (donneur, centre) + accès administrateur,
    et limitation des tentatives."""
    template_name = 'comptes/connexion.html'
    bloque = False
    erreur_profil = ''

    @property
    def profil_choisi(self):
        """Profil demandé dans l'adresse (?profil=) ou dans le formulaire ; « donneur » par défaut."""
        profil = self.request.POST.get('profil') or self.request.GET.get('profil')
        return profil if profil in PROFILS else 'donneur'

    def post(self, request, *args, **kwargs):
        cle = _cle(request, request.POST.get('username', ''))
        if cache.get(cle, 0) >= MAX_ECHECS:
            self.bloque = True
            return self.get(request, *args, **kwargs)
        return super().post(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        contexte = super().get_context_data(**kwargs)
        contexte['bloque'] = self.bloque
        contexte['profil'] = self.profil_choisi
        contexte['erreur_profil'] = self.erreur_profil
        return contexte

    def form_invalid(self, form):
        cle = _cle(self.request, self.request.POST.get('username', ''))
        cache.set(cle, cache.get(cle, 0) + 1, DUREE_BLOCAGE)
        return super().form_invalid(form)

    def form_valid(self, form):
        # Le bouton choisi doit correspondre au rôle du compte (sans « profil » envoyé,
        # par exemple depuis un ancien formulaire, aucune vérification n'est faite).
        if self.request.POST.get('profil') in PROFILS:
            reel = role(form.get_user())
            if reel != self.profil_choisi:
                if reel:
                    self.erreur_profil = (
                        f'Ce compte est un compte {LIBELLES_PROFILS[reel].lower()}. '
                        + ('Utilisez l’adresse de connexion administrateur '
                           '(…/connexion/?profil=admin).' if reel == 'admin'
                           else f'Cliquez sur « {LIBELLES_PROFILS[reel]} » ci-dessus.'))
                else:
                    self.erreur_profil = 'Ce compte n’a accès à aucun espace.'
                return self.render_to_response(self.get_context_data(form=form))
        cache.delete(_cle(self.request, self.request.POST.get('username', '')))
        return super().form_valid(form)

    def get_default_redirect_url(self):
        # Après la connexion, chaque rôle arrive sur sa propre page
        return url_accueil(self.request.user)


class FormulaireMotDePasse(PasswordChangeForm):
    def clean_new_password1(self):
        nouveau = self.cleaned_data.get('new_password1')
        if nouveau and self.user.check_password(nouveau):
            raise ValidationError(
                "Le nouveau mot de passe doit être différent de l'ancien.")
        return nouveau


class ChangerMotDePasseView(PasswordChangeView):
    """Changement de mot de passe (obligatoire à la première connexion d'un donneur)."""
    form_class = FormulaireMotDePasse
    template_name = 'comptes/changer_mot_de_passe.html'

    def form_valid(self, form):
        reponse = super().form_valid(form)
        donneur = getattr(self.request.user, 'donneur', None)
        if donneur is not None and donneur.mot_de_passe_temporaire:
            donneur.mot_de_passe_temporaire = False
            donneur.save(update_fields=['mot_de_passe_temporaire'])
        messages.success(self.request, 'Votre mot de passe a été modifié.')
        return reponse

    def get_success_url(self):
        return url_accueil(self.request.user)


@login_required
def mon_espace(request):
    """Envoie l'utilisateur connecté vers l'accueil de son rôle."""
    return redirect(url_accueil(request.user))