from datetime import date, timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from centres.models import BesoinSang
from comptes.roles import donneur_requis

from django.views.decorators.http import require_POST

from .forms import INTERVALLE_SEMAINES, DemandeDonForm, DemandeModificationForm, DemandeProfilForm
from .models import DemandeDon, DemandeProfil, RendezVous


def _contexte(request, page):
    """Éléments communs aux pages de l'espace donneur (menu vertical de gauche)."""
    donneur = request.user.donneur
    c = donneur.candidature
    return {
        'donneur': donneur,
        'c': c,
        'page': page,
        'initiales': f'{c.prenom[:1]}{c.nom[:1]}'.upper(),
        'nb_a_venir': donneur.rendez_vous.filter(
            statut=RendezVous.Statut.PLANIFIE, date_heure__gte=timezone.now()).count(),
    }


@donneur_requis
def accueil_donneur(request):
    """Accueil : besoins en sang publiés par les centres."""
    contexte = _contexte(request, 'accueil')
    groupe = contexte['c'].groupe_sanguin

    besoins = (BesoinSang.objects.en_cours()
               .filter(centre__actif=True)
               .select_related('centre')
               .par_priorite())

    # Un donneur ne voit que les publications de son groupe sanguin (ou de « tous les groupes »).
    # Sans groupe renseigné, il voit toutes les publications.
    if groupe:
        besoins = besoins.filter(Q(groupe_sanguin='') | Q(groupe_sanguin=groupe))

    page = Paginator(besoins, 6).get_page(request.GET.get('page'))
    deja_demandes = set(contexte['donneur'].demandes_don.filter(
        statut=DemandeDon.Statut.EN_ATTENTE).values_list('besoin_id', flat=True))
    for besoin in page:
        besoin.est_concerne = besoin.concerne(groupe)
        besoin.deja_demande = besoin.pk in deja_demandes

    contexte.update({'besoins': page})
    return render(request, 'donneurs/accueil.html', contexte)


@donneur_requis
def profil(request):
    """Mon profil : informations, et état de la dernière demande de modification."""
    contexte = _contexte(request, 'profil')
    derniere = contexte['donneur'].demandes_profil.first()
    contexte.update({
        'derniere_demande': derniere,
        'en_attente': bool(derniere and derniere.statut == DemandeProfil.Statut.EN_ATTENTE),
    })
    return render(request, 'donneurs/profil.html', contexte)


@donneur_requis
def profil_modifier(request):
    """Envoie à l'administrateur une demande de modification des données du profil."""
    contexte = _contexte(request, 'profil')
    donneur = contexte['donneur']

    if donneur.demandes_profil.filter(statut=DemandeProfil.Statut.EN_ATTENTE).exists():
        messages.info(request, 'Une demande de modification est déjà en attente de traitement.')
        return redirect('donneur_profil')

    if request.method == 'POST':
        form = DemandeProfilForm(request.POST, candidature=contexte['c'])
        if form.is_valid():
            DemandeProfil.objects.create(
                donneur=donneur, changements=form.changements, motif=form.cleaned_data['motif'])
            messages.success(
                request,
                'Votre demande a été envoyée à l’administrateur. '
                'Vos informations ne changeront qu’une fois la demande acceptée.')
            return redirect('donneur_profil')
    else:
        form = DemandeProfilForm(candidature=contexte['c'])

    contexte['form'] = form
    return render(request, 'donneurs/profil_modifier.html', contexte)


@donneur_requis
def mes_rendez_vous(request):
    """Mes RDVs : rendez-vous à venir et historique."""
    contexte = _contexte(request, 'rdv')
    maintenant = timezone.now()
    rendez_vous = list(
        contexte['donneur'].rendez_vous.select_related('centre').prefetch_related('demandes'))

    a_venir = [r for r in rendez_vous
               if r.statut == RendezVous.Statut.PLANIFIE and r.date_heure >= maintenant]
    historique = [r for r in reversed(rendez_vous) if r not in a_venir]

    demandes_don = list(contexte['donneur'].demandes_don.select_related('centre')[:6])

    contexte.update({'a_venir': a_venir, 'historique': historique, 'demandes_don': demandes_don})
    return render(request, 'donneurs/rendez_vous.html', contexte)


@donneur_requis
def demander_modification(request, pk):
    """Le donneur demande de changer la date d'un de SES rendez-vous."""
    # Filtrer sur le donneur connecté : impossible d'ouvrir le rendez-vous d'un autre
    rdv = get_object_or_404(
        RendezVous.objects.select_related('centre'),
        pk=pk, donneur=request.user.donneur)

    if not rdv.modifiable:
        messages.error(
            request,
            'Ce rendez-vous ne peut pas faire l’objet d’une demande de modification.')
        return redirect('donneur_rdv')

    if request.method == 'POST':
        form = DemandeModificationForm(request.POST)
        if form.is_valid():
            demande = form.save(commit=False)
            demande.rendez_vous = rdv
            demande.save()
            messages.success(
                request,
                'Votre demande a été envoyée. Le centre vous répondra prochainement.')
            return redirect('donneur_rdv')
    else:
        form = DemandeModificationForm()

    return render(request, 'donneurs/demande_modification.html', {
        'rdv': rdv,
        'form': form,
        'demain': date.today() + timedelta(days=1),
    })


@donneur_requis
def donner(request, pk):
    """« Donner » : le donneur propose une date de don au centre qui a publié le besoin."""
    donneur = request.user.donneur
    # Seules les publications en cours d'un centre actif sont accessibles
    besoin = get_object_or_404(
        BesoinSang.objects.en_cours().filter(centre__actif=True).select_related('centre'), pk=pk)

    groupe = donneur.candidature.groupe_sanguin
    refus = None
    # Refusé seulement si le groupe du donneur est connu et ne correspond pas
    if groupe and not besoin.concerne(groupe):
        refus = 'Cette publication ne concerne pas votre groupe sanguin.'
    elif donneur.rendez_vous.filter(
            statut=RendezVous.Statut.PLANIFIE, date_heure__gt=timezone.now()).exists():
        refus = 'Vous avez déjà un rendez-vous planifié : retrouvez-le dans « Mes RDVs ».'
    elif donneur.demandes_don.filter(statut=DemandeDon.Statut.EN_ATTENTE).exists():
        refus = 'Vous avez déjà une demande de don en attente de réponse.'
    if refus:
        messages.error(request, refus)
        return redirect('donneur_accueil')

    if request.method == 'POST':
        form = DemandeDonForm(request.POST, donneur=donneur, besoin=besoin)
        if form.is_valid():
            DemandeDon.objects.create(
                donneur=donneur, centre=besoin.centre, besoin=besoin,
                date_souhaitee=form.cleaned_data['date_souhaitee'])
            messages.success(
                request,
                f'Votre demande a été envoyée au {besoin.centre.nom}. '
                'Le centre vous confirmera le rendez-vous.')
            return redirect('donneur_rdv')
    else:
        form = DemandeDonForm(donneur=donneur, besoin=besoin)

    contexte = _contexte(request, 'accueil')
    contexte.update({'besoin': besoin, 'form': form, 'groupe_inconnu': not groupe})
    return render(request, 'donneurs/donner.html', contexte)


@donneur_requis
@require_POST
def annuler_demande_don(request, pk):
    """Le donneur retire sa demande tant que le centre n'a pas répondu."""
    demande = get_object_or_404(
        DemandeDon, pk=pk, donneur=request.user.donneur, statut=DemandeDon.Statut.EN_ATTENTE)
    demande.statut = DemandeDon.Statut.ANNULEE
    demande.save(update_fields=['statut'])
    messages.success(request, 'Votre demande de don a été annulée.')
    return redirect('donneur_rdv')


@donneur_requis
def statistiques_donneur(request):
    """Statistiques personnelles du donneur : dons, prochain don possible, demandes."""
    contexte = _contexte(request, 'stats')
    donneur, c = contexte['donneur'], contexte['c']
    aujourdhui = timezone.localdate()

    effectues = donneur.rendez_vous.filter(statut=RendezVous.Statut.EFFECTUE)
    dernier = effectues.order_by('-date_heure').first()

    # Prochain don possible : délai minimal entre deux dons (8 semaines homme, 12 femme)
    semaines = INTERVALLE_SEMAINES.get(c.sexe, 12)
    prochain = None
    if dernier:
        prochain = timezone.localtime(dernier.date_heure).date() + timedelta(weeks=semaines)
    peut_donner = prochain is None or prochain <= aujourdhui

    demandes = {s: 0 for s in DemandeDon.Statut.values}
    for demande in donneur.demandes_don.all():
        demandes[demande.statut] += 1

    # Publications visibles par ce donneur : son groupe et « tous les groupes »
    besoins = BesoinSang.objects.en_cours().filter(centre__actif=True)
    groupe = c.groupe_sanguin
    if groupe:
        besoins = besoins.filter(Q(groupe_sanguin='') | Q(groupe_sanguin=groupe))

    contexte.update({
        'nb_dons': effectues.count(),
        'dernier_don': timezone.localtime(dernier.date_heure).date() if dernier else None,
        'prochain_don': prochain,
        'peut_donner': peut_donner,
        'nb_a_venir_total': contexte['nb_a_venir'],
        'nb_annules': donneur.rendez_vous.filter(statut=RendezVous.Statut.ANNULE).count(),
        'demandes': demandes,
        'nb_demandes': sum(demandes.values()),
        'nb_besoins': besoins.count(),
        'membre_depuis': timezone.localtime(donneur.date_creation).date(),
    })
    return render(request, 'donneurs/statistiques.html', contexte)