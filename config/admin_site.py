from django.contrib import admin
from django.contrib.auth import REDIRECT_FIELD_NAME
from django.contrib.auth.views import redirect_to_login
from django.http import HttpResponseRedirect
from django.urls import reverse

from candidatures.models import Candidature
from donneurs.models import DemandeProfil
from gestion.statistiques import calculer_statistiques

# Ordre d'affichage des applications et des modèles dans l'administration
ORDRE_APPLICATIONS = ['candidatures', 'donneurs', 'centres', 'auth']
ORDRE_MODELES = [
    'Candidature', 'DemandeProfil', 'Donneur', 'RendezVous', 'DemandeDon',
    'DemandeModification', 'Centre', 'BesoinSang', 'AgentCentre',
]


class DonVieAdminSite(admin.AdminSite):
    """Administration DonVie : tableau de bord statistique, connexion commune et thème rouge."""
    site_header = 'DonVie – Administration'
    site_title = 'DonVie'
    index_title = 'Tableau de bord'
    site_url = '/'
    index_template = 'admin/donvie_index.html'

    def login(self, request, extra_context=None):
        """La connexion se fait sur la page de connexion de DonVie (mode administrateur)."""
        if request.method == 'GET' and self.has_permission(request):
            suite = request.GET.get(REDIRECT_FIELD_NAME) or reverse('admin:index', current_app=self.name)
            return HttpResponseRedirect(suite)
        suite = request.GET.get(REDIRECT_FIELD_NAME) or reverse('admin:index', current_app=self.name)
        return redirect_to_login(suite, reverse('connexion') + '?profil=admin')

    def index(self, request, extra_context=None):
        """Tableau de bord : éléments à traiter + statistiques."""
        contexte = {
            **calculer_statistiques(),
            'a_traiter': {
                'candidatures': Candidature.objects.filter(
                    statut=Candidature.Statut.EN_ATTENTE).count(),
                'profils': DemandeProfil.objects.filter(
                    statut=DemandeProfil.Statut.EN_ATTENTE).count(),
            },
        }
        contexte.update(extra_context or {})
        return super().index(request, contexte)

    def get_app_list(self, request, app_label=None):
        liste = super().get_app_list(request, app_label)
        liste.sort(key=lambda app: (ORDRE_APPLICATIONS.index(app['app_label'])
                                    if app['app_label'] in ORDRE_APPLICATIONS else 99))
        for app in liste:
            app['models'].sort(key=lambda m: (ORDRE_MODELES.index(m['object_name'])
                                              if m['object_name'] in ORDRE_MODELES else 99,
                                              str(m['name'])))
        return liste