from collections import Counter
from datetime import date, datetime, time

from django.db.models import Count, Q
from django.db.models.functions import Lower
from django.utils import timezone

from candidatures.models import Candidature
from centres.models import Centre
from donneurs.models import DemandeModification, Donneur, RendezVous

MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin',
        'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.']
TRANCHES_AGE = [(18, 25), (26, 35), (36, 45), (46, 55), (56, 65)]


def derniers_mois(aujourdhui, nombre=6):
    """Premier jour de chacun des derniers mois, du plus ancien au plus récent."""
    annee, mois = aujourdhui.year, aujourdhui.month
    resultat = []
    for _ in range(nombre):
        resultat.append(date(annee, mois, 1))
        mois -= 1
        if mois == 0:
            mois, annee = 12, annee - 1
    return resultat[::-1]


def etiquette_mois(premier_jour):
    return f'{MOIS[premier_jour.month - 1]} {premier_jour.year}'


def age(naissance, aujourdhui):
    """Âge en années complètes."""
    return aujourdhui.year - naissance.year - (
        (aujourdhui.month, aujourdhui.day) < (naissance.month, naissance.day))


def compter_par_mois(dates, mois):
    """Nombre de dates (datetime) qui tombent dans chacun des mois demandés."""
    compteur = Counter(timezone.localtime(d).date().replace(day=1) for d in dates)
    return [compteur.get(m, 0) for m in mois]


def delai_texte(heures):
    """Délai lisible : « 5.5 h » ou « 2.4 j »."""
    if heures is None:
        return '—'
    return f'{heures} h' if heures < 48 else f'{round(heures / 24, 1)} j'


def calculer_statistiques():
    """Rassemble tous les chiffres de la page de statistiques."""
    aujourdhui = timezone.localdate()
    maintenant = timezone.now()
    mois = derniers_mois(aujourdhui)
    debut = timezone.make_aware(datetime.combine(mois[0], time.min))

    # --- Candidatures ---
    par_statut = {valeur: 0 for valeur in Candidature.Statut.values}
    for ligne in Candidature.objects.values('statut').annotate(n=Count('id')):
        par_statut[ligne['statut']] = ligne['n']
    total_candidatures = sum(par_statut.values())
    decidees = par_statut['acceptee'] + par_statut['refusee']
    taux_acceptation = round(100 * par_statut['acceptee'] / decidees) if decidees else None

    delais = [
        (decision - creation).total_seconds()
        for creation, decision in Candidature.objects
        .filter(date_decision__isnull=False)
        .values_list('date_creation', 'date_decision')]
    delai_heures = round(sum(delais) / len(delais) / 3600, 1) if delais else None

    candidatures_par_mois = compter_par_mois(
        Candidature.objects.filter(date_creation__gte=debut)
        .values_list('date_creation', flat=True), mois)

    # --- Rendez-vous et dons ---
    dons_effectues = RendezVous.objects.filter(
        statut=RendezVous.Statut.EFFECTUE).count()
    rdv_a_venir = RendezVous.objects.filter(
        statut=RendezVous.Statut.PLANIFIE, date_heure__gte=maintenant).count()
    dons_par_mois = compter_par_mois(
        RendezVous.objects.filter(
            statut=RendezVous.Statut.EFFECTUE, date_heure__gte=debut)
        .values_list('date_heure', flat=True), mois)

    # --- Donneurs ---
    nb_donneurs = Donneur.objects.count()

    comptes = {}
    for ligne in Donneur.objects.values('candidature__groupe_sanguin').annotate(n=Count('id')):
        comptes[ligne['candidature__groupe_sanguin'] or 'Non renseigné'] = ligne['n']
    etiquettes_groupes = [g for g, _ in Candidature.GROUPES] + ['Non renseigné']
    valeurs_groupes = [comptes.get(g, 0) for g in etiquettes_groupes]

    ages = [age(naissance, aujourdhui) for naissance in
            Donneur.objects.values_list('candidature__date_naissance', flat=True)]
    tranches = []
    for bas, haut in TRANCHES_AGE:
        n = sum(1 for a in ages if bas <= a <= haut)
        tranches.append({
            'libelle': f'{bas}–{haut} ans', 'n': n,
            'pct': round(100 * n / nb_donneurs) if nb_donneurs else 0})

    villes = (Donneur.objects.annotate(ville=Lower('candidature__ville'))
              .values('ville').annotate(n=Count('id')).order_by('-n', 'ville')[:5])
    top_villes = [(ligne['ville'].title(), ligne['n']) for ligne in villes]

    # --- Centres et demandes de modification ---
    centres = Centre.objects.annotate(
        planifies=Count('rendez_vous', filter=Q(rendez_vous__statut=RendezVous.Statut.PLANIFIE)),
        effectues=Count('rendez_vous', filter=Q(rendez_vous__statut=RendezVous.Statut.EFFECTUE)),
        annules=Count('rendez_vous', filter=Q(rendez_vous__statut=RendezVous.Statut.ANNULE)),
    ).order_by('-effectues', 'nom')

    demandes = {valeur: 0 for valeur in DemandeModification.Statut.values}
    for ligne in DemandeModification.objects.values('statut').annotate(n=Count('id')):
        demandes[ligne['statut']] = ligne['n']

    return {
        'kpi': {
            'total_candidatures': total_candidatures,
            'en_attente': par_statut['en_attente'],
            'taux_acceptation': taux_acceptation,
            'delai': delai_texte(delai_heures),
            'nb_donneurs': nb_donneurs,
            'dons_effectues': dons_effectues,
            'rdv_a_venir': rdv_a_venir,
        },
        'centres': centres,
        'villes': top_villes,
        'tranches': tranches,
        'demandes': demandes,
        # Données des graphiques (transmises au JavaScript avec json_script)
        'graphiques': {
            'statuts': {
                'etiquettes': ['En attente', 'Acceptées', 'Refusées'],
                'valeurs': [par_statut['en_attente'], par_statut['acceptee'],
                            par_statut['refusee']],
            },
            'mois': {
                'etiquettes': [etiquette_mois(m) for m in mois],
                'candidatures': candidatures_par_mois,
                'dons': dons_par_mois,
            },
            'groupes': {'etiquettes': etiquettes_groupes, 'valeurs': valeurs_groupes},
        },
    }