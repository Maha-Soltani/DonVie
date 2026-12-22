import re
from urllib.parse import quote_plus

from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse

from .forms import CandidatureForm
from .models import Candidature


def _carte(adresse):
    """Lien Google Maps vers une adresse (aucune clé API nécessaire)."""
    return 'https://www.google.com/maps/search/?api=1&query=' + quote_plus(f'{adresse}, Tunisie')


CENTRES_TRANSFUSION = [
    {'nom': 'Centre National de Transfusion Sanguine (CNTS)', 'ville': 'Tunis',
     'adresse': 'Rue Djebel Lakhdar, Tunis', 'national': True},
    {'nom': 'CRTS Sousse', 'ville': 'Sousse', 'adresse': 'CHU Farhat Hached, Sousse'},
    {'nom': 'CRTS Sfax', 'ville': 'Sfax', 'adresse': 'Angle Majida Boulila, route El Aïn, Sfax'},
    {'nom': 'CRTS Jendouba', 'ville': 'Jendouba', 'adresse': 'Hôpital Régional de Jendouba'},
    {'nom': 'CRTS Gabès', 'ville': 'Gabès', 'adresse': 'Hôpital Régional de Gabès'},
    {'nom': 'CRTS Gafsa', 'ville': 'Gafsa', 'adresse': 'Hôpital Régional de Gafsa'},
]

for _c in CENTRES_TRANSFUSION:
    _c['carte'] = _carte(_c['adresse'])
    _c['itineraire'] = ('https://www.google.com/maps/dir/?api=1&destination='
                        + quote_plus(f"{_c['adresse']}, Tunisie"))


# --- Galerie : les photos sont lues dans le dossier static/galerie ---
DOSSIER_GALERIE = settings.BASE_DIR / 'static' / 'galerie'
EXTENSIONS_IMAGES = {'.jpg', '.jpeg', '.png', '.webp', '.gif'}

# Libellés des photos : 'nom-du-fichier.jpg': 'Libellé affiché'.
# Une photo absente de cette liste prend son nom de fichier comme libellé.
LIBELLES_GALERIE = {
    # 'collecte-sfax.jpg': 'Collecte de sang à Sfax',
}


def _galerie():
    """Liste les photos de static/galerie, triées par nom de fichier."""
    if not DOSSIER_GALERIE.is_dir():
        return []
    photos = []
    for chemin in sorted(DOSSIER_GALERIE.iterdir(), key=lambda p: p.name.lower()):
        if chemin.suffix.lower() not in EXTENSIONS_IMAGES:
            continue
        libelle = LIBELLES_GALERIE.get(chemin.name)
        if not libelle:
            # « 01-collecte_sfax.jpg » devient « Collecte sfax »
            nom = re.sub(r'^\d+[-_ ]*', '', chemin.stem)
            libelle = nom.replace('-', ' ').replace('_', ' ').strip().capitalize() or chemin.stem
        photos.append({'fichier': f'galerie/{chemin.name}', 'libelle': libelle})
    return photos


def accueil(request):
    """Affiche la page d'accueil et enregistre les candidatures."""
    if request.method == 'POST':
        form = CandidatureForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(
                request,
                "Candidature envoyée. Un administrateur va l’étudier ; vous "
                "recevrez vos identifiants par SMS et par email si elle est acceptée."
            )
            return redirect(reverse('accueil') + '#candidater')
        # Formulaire invalide : on réaffiche la page avec les erreurs
        # et les valeurs déjà saisies.
    else:
        form = CandidatureForm()

    return render(request, 'accueil.html', {
        'form': form,
        'sexes': Candidature.SEXES,
        'groupes': Candidature.GROUPES,
        'centres_transfusion': CENTRES_TRANSFUSION,
        'galerie': _galerie(),
    })