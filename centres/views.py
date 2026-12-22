from datetime import datetime, time

from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from comptes.roles import centre_requis
from donneurs.models import DemandeDon, DemandeModification, RendezVous

from .forms import AccepterDemandeForm, BesoinSangForm, RefuserDemandeForm, RendezVousForm
from .models import BesoinSang


def _centre(request):
    """Le centre de l'agent connecté : toutes les vues se limitent à lui."""
    return request.user.agent_centre.centre


@centre_requis
def tableau(request):
    """Tableau de bord : chiffres clés et demandes à traiter."""
    centre = _centre(request)
    maintenant = timezone.now()
    rdvs = RendezVous.objects.filter(centre=centre)
    a_venir = rdvs.filter(statut=RendezVous.Statut.PLANIFIE, date_heure__gte=maintenant)
    demandes = (DemandeModification.objects
                .filter(rendez_vous__centre=centre,
                        statut=DemandeModification.Statut.EN_ATTENTE)
                .select_related('rendez_vous__donneur__candidature')
                .order_by('date_demande'))
    debut_mois = timezone.localtime(maintenant).replace(
        day=1, hour=0, minute=0, second=0, microsecond=0)

    return render(request, 'centres/tableau.html', {
        'centre': centre,
        'nb_a_venir': a_venir.count(),
        'nb_demandes': demandes.count(),
        'nb_demandes_don': DemandeDon.objects.filter(
            centre=centre, statut=DemandeDon.Statut.EN_ATTENTE).count(),
        'nb_effectues_mois': rdvs.filter(
            statut=RendezVous.Statut.EFFECTUE, date_heure__gte=debut_mois).count(),
        'demandes': demandes[:10],
        'prochains': a_venir.select_related('donneur__candidature').order_by('date_heure')[:5],
    })


@centre_requis
def rendez_vous(request):
    """Liste des rendez-vous du centre (à venir, passés ou tous)."""
    centre = _centre(request)
    maintenant = timezone.now()
    filtre = request.GET.get('filtre', 'a_venir')

    rdvs = RendezVous.objects.filter(centre=centre).select_related('donneur__candidature')
    a_venir = Q(statut=RendezVous.Statut.PLANIFIE, date_heure__gte=maintenant)
    if filtre == 'passes':
        rdvs = rdvs.exclude(a_venir).order_by('-date_heure')
    elif filtre == 'tous':
        rdvs = rdvs.order_by('-date_heure')
    else:
        filtre = 'a_venir'
        rdvs = rdvs.filter(a_venir).order_by('date_heure')

    return render(request, 'centres/rendez_vous.html', {
        'centre': centre, 'rdvs': rdvs, 'filtre': filtre, 'maintenant': maintenant,
    })


@centre_requis
def rendez_vous_nouveau(request):
    """Le centre fixe un rendez-vous pour un donneur."""
    centre = _centre(request)
    if request.method == 'POST':
        form = RendezVousForm(request.POST)
        if form.is_valid():
            rdv = form.save(commit=False)
            rdv.centre = centre
            rdv.save()
            messages.success(request, f'Rendez-vous créé pour {rdv.donneur}.')
            return redirect('centre_rdv')
    else:
        form = RendezVousForm()
    return render(request, 'centres/rdv_nouveau.html', {
        'centre': centre, 'form': form,
        'donneurs': form.fields['donneur'].queryset,
    })


@centre_requis
@require_POST
def rendez_vous_statut(request, pk):
    """Marque un rendez-vous comme effectué ou l'annule."""
    # Filtre sur le centre : impossible d'agir sur le rendez-vous d'un autre centre
    rdv = get_object_or_404(RendezVous, pk=pk, centre=_centre(request))

    if rdv.statut != RendezVous.Statut.PLANIFIE:
        messages.error(request, 'Ce rendez-vous n’est plus planifié.')
        return redirect('centre_rdv')

    action = request.POST.get('action')
    if action == 'effectue':
        if rdv.date_heure > timezone.now():
            messages.error(request, 'Ce rendez-vous n’a pas encore eu lieu.')
            return redirect('centre_rdv')
        rdv.statut = RendezVous.Statut.EFFECTUE
        message = f'Don enregistré pour {rdv.donneur}.'
    elif action == 'annule':
        rdv.statut = RendezVous.Statut.ANNULE
        # Les demandes de modification en attente n'ont plus d'objet
        rdv.demandes.filter(statut=DemandeModification.Statut.EN_ATTENTE).update(
            statut=DemandeModification.Statut.REFUSEE,
            reponse='Rendez-vous annulé par le centre.',
            date_reponse=timezone.now())
        message = f'Rendez-vous de {rdv.donneur} annulé.'
    else:
        messages.error(request, 'Action inconnue.')
        return redirect('centre_rdv')

    rdv.save(update_fields=['statut'])
    messages.success(request, message)
    return redirect('centre_rdv')


@centre_requis
def demande(request, pk):
    """Traitement d'une demande de modification : accepter ou refuser."""
    demande = get_object_or_404(
        DemandeModification.objects.select_related(
            'rendez_vous__donneur__candidature', 'rendez_vous__centre'),
        pk=pk, rendez_vous__centre=_centre(request))
    rdv = demande.rendez_vous
    form_accepter = form_refuser = None

    if request.method == 'POST':
        if (demande.statut != DemandeModification.Statut.EN_ATTENTE
                or rdv.statut != RendezVous.Statut.PLANIFIE):
            messages.error(request, 'Cette demande ne peut plus être traitée.')
            return redirect('centre_tableau')

        action = request.POST.get('action')
        if action == 'accepter':
            form_accepter = AccepterDemandeForm(request.POST)
            if form_accepter.is_valid():
                rdv.date_heure = form_accepter.cleaned_data['date_heure']
                rdv.save(update_fields=['date_heure'])
                demande.statut = DemandeModification.Statut.ACCEPTEE
                demande.reponse = form_accepter.cleaned_data['reponse']
                demande.date_reponse = timezone.now()
                demande.save()
                messages.success(request, 'Demande acceptée : le rendez-vous a été déplacé.')
                return redirect('centre_tableau')
        elif action == 'refuser':
            form_refuser = RefuserDemandeForm(request.POST)
            if form_refuser.is_valid():
                demande.statut = DemandeModification.Statut.REFUSEE
                demande.reponse = form_refuser.cleaned_data['reponse']
                demande.date_reponse = timezone.now()
                demande.save()
                messages.success(request, 'Demande refusée : le donneur en sera informé.')
                return redirect('centre_tableau')

    return render(request, 'centres/demande.html', {
        'centre': _centre(request), 'd': demande, 'rdv': rdv,
        'form_accepter': form_accepter, 'form_refuser': form_refuser,
        # Proposition par défaut : la date demandée, à 9 h
        'proposition': datetime.combine(demande.nouvelle_date, time(9, 0)),
    })


@centre_requis
def besoins(request):
    """Publications du centre : besoins en sang visibles par les donneurs."""
    centre = _centre(request)
    return render(request, 'centres/besoins.html', {
        'centre': centre,
        'besoins': centre.besoins.all(),
    })


@centre_requis
def besoin_nouveau(request):
    """Publier un nouveau besoin en sang."""
    centre = _centre(request)
    if request.method == 'POST':
        form = BesoinSangForm(request.POST)
        if form.is_valid():
            besoin = form.save(commit=False)
            besoin.centre = centre          # toujours le centre de l'agent connecté
            besoin.save()
            messages.success(request, 'Le besoin en sang a été publié.')
            return redirect('centre_besoins')
    else:
        form = BesoinSangForm()
    return render(request, 'centres/besoin_nouveau.html', {'centre': centre, 'form': form})


@centre_requis
@require_POST
def besoin_cloturer(request, pk):
    """Retire une publication de la liste des donneurs."""
    besoin = get_object_or_404(BesoinSang, pk=pk, centre=_centre(request))
    besoin.actif = False
    besoin.save(update_fields=['actif'])
    messages.success(request, 'La publication a été clôturée.')
    return redirect('centre_besoins')


@centre_requis
@require_POST
def besoin_supprimer(request, pk):
    """Supprime définitivement une publication du centre."""
    besoin = get_object_or_404(BesoinSang, pk=pk, centre=_centre(request))
    besoin.delete()
    messages.success(request, 'La publication a été supprimée.')
    return redirect('centre_besoins')


@centre_requis
def demandes_don(request):
    """Demandes de don reçues suite aux publications du centre."""
    centre = _centre(request)
    demandes = (centre.demandes_don
                .select_related('donneur__candidature', 'besoin', 'rendez_vous'))
    return render(request, 'centres/demandes_don.html', {
        'centre': centre,
        'en_attente': demandes.filter(statut=DemandeDon.Statut.EN_ATTENTE).order_by('date_demande'),
        'traitees': demandes.exclude(statut=DemandeDon.Statut.EN_ATTENTE)[:20],
    })


@centre_requis
def demande_don(request, pk):
    """Traiter une demande de don : fixer l'heure du rendez-vous ou refuser."""
    centre = _centre(request)
    # Filtrer sur le centre : impossible de traiter la demande d'un autre centre
    demande = get_object_or_404(
        DemandeDon.objects.select_related('donneur__candidature', 'besoin'), pk=pk, centre=centre)

    if demande.statut != DemandeDon.Statut.EN_ATTENTE:
        messages.info(request, 'Cette demande a déjà été traitée.')
        return redirect('centre_demandes_don')

    form_accepter = form_refuser = None
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'accepter':
            form_accepter = AccepterDemandeForm(request.POST)
            if form_accepter.is_valid():
                donneur = demande.donneur
                with transaction.atomic():
                    demande = DemandeDon.objects.select_for_update().get(pk=demande.pk)
                    if demande.statut != DemandeDon.Statut.EN_ATTENTE:
                        messages.info(request, 'Cette demande a déjà été traitée.')
                        return redirect('centre_demandes_don')
                    if donneur.rendez_vous.filter(
                            statut=RendezVous.Statut.PLANIFIE,
                            date_heure__gt=timezone.now()).exists():
                        form_accepter.add_error(
                            None, 'Ce donneur a déjà un rendez-vous planifié.')
                    else:
                        rdv = RendezVous.objects.create(
                            donneur=donneur, centre=centre,
                            date_heure=form_accepter.cleaned_data['date_heure'])
                        demande.statut = DemandeDon.Statut.ACCEPTEE
                        demande.rendez_vous = rdv
                        demande.reponse = form_accepter.cleaned_data['reponse']
                        demande.date_reponse = timezone.now()
                        demande.save()
                        messages.success(request, 'La demande est acceptée : le rendez-vous est créé.')
                        return redirect('centre_demandes_don')
        elif action == 'refuser':
            form_refuser = RefuserDemandeForm(request.POST)
            if form_refuser.is_valid():
                demande.statut = DemandeDon.Statut.REFUSEE
                demande.reponse = form_refuser.cleaned_data['reponse']
                demande.date_reponse = timezone.now()
                demande.save()
                messages.success(request, 'La demande a été refusée.')
                return redirect('centre_demandes_don')

    proposition = datetime.combine(demande.date_souhaitee, time(9, 0))
    return render(request, 'centres/demande_don.html', {
        'centre': centre,
        'd': demande,
        'form_accepter': form_accepter,
        'form_refuser': form_refuser,
        'proposition': proposition,
    })