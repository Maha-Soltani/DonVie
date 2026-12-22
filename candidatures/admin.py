import mimetypes

from django.contrib import admin, messages
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied
from django.db import transaction
from django.db.models import Count
from django.http import FileResponse, Http404, HttpResponseRedirect
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html

from gestion.services import envoyer_identifiants

from .models import Candidature


class StatutFilter(admin.SimpleListFilter):
    """Filtre « Statut » avec le nombre de candidatures, comme les anciens onglets."""
    title = 'statut'
    parameter_name = 'statut'

    def lookups(self, request, model_admin):
        compteurs = dict(Candidature.objects.values_list('statut').annotate(n=Count('id')))
        libelles = {'en_attente': 'En attente', 'acceptee': 'Acceptées', 'refusee': 'Refusées'}
        etiquettes = [(valeur, f'{libelles[valeur]} ({compteurs.get(valeur, 0)})')
                      for valeur in Candidature.Statut.values]
        return [('toutes', f'Toutes ({sum(compteurs.values())})')] + etiquettes

    def queryset(self, request, queryset):
        if self.value() in Candidature.Statut.values:
            return queryset.filter(statut=self.value())
        return queryset

    def choices(self, changelist):
        # « Toutes » est l'état par défaut : il n'a pas besoin d'être sélectionné
        for valeur, libelle in self.lookup_choices:
            if valeur == 'toutes':
                yield {
                    'selected': self.value() in (None, 'toutes'),
                    'query_string': changelist.get_query_string(remove=[self.parameter_name]),
                    'display': libelle,
                }
            else:
                yield {
                    'selected': self.value() == str(valeur),
                    'query_string': changelist.get_query_string({self.parameter_name: valeur}),
                    'display': libelle,
                }


@admin.register(Candidature)
class CandidatureAdmin(admin.ModelAdmin):
    list_display = ('candidat', 'cin', 'ville', 'groupe', 'statut_badge', 'compte', 'date_creation')
    list_display_links = ('candidat',)
    list_filter = (StatutFilter, 'groupe_sanguin', 'ville', 'date_creation')
    search_fields = ('nom', 'prenom', 'cin', 'email', 'telephone')
    date_hierarchy = 'date_creation'
    list_per_page = 20
    actions = ['accepter_candidatures', 'creer_comptes_donneurs']
    change_form_template = 'admin/candidatures/candidature/change_form.html'

    fieldsets = (
        ('Candidat', {'fields': (('prenom', 'nom'), 'date_naissance', 'sexe', 'cin',
                                 'telephone', 'email', 'ville')}),
        ('Informations pour le don', {'fields': ('groupe_sanguin', 'poids', 'sante', 'consentement')}),
        ('Carte CIN', {'fields': ('apercu_cin_recto', 'apercu_cin_verso')}),
        ('Décision', {'fields': ('statut', 'motif_refus', 'date_creation', 'date_decision',
                                 'traitee_par', 'compte')}),
    )
    CHAMPS_EN_LECTURE = (
        'prenom', 'nom', 'date_naissance', 'sexe', 'cin', 'telephone', 'email', 'ville',
        'groupe_sanguin', 'poids', 'sante', 'consentement', 'statut', 'date_creation',
        'date_decision', 'traitee_par', 'apercu_cin_recto', 'apercu_cin_verso', 'compte')

    # ---------- colonnes ----------
    def get_queryset(self, request):
        return super().get_queryset(request).select_related('donneur', 'traitee_par')

    @admin.display(description='Candidat', ordering='nom')
    def candidat(self, obj):
        return f'{obj.prenom} {obj.nom.upper()}'

    @admin.display(description='Groupe', ordering='groupe_sanguin')
    def groupe(self, obj):
        return obj.groupe_sanguin or '—'

    @admin.display(description='Statut', ordering='statut')
    def statut_badge(self, obj):
        return format_html('<span class="badge badge-{}">{}</span>',
                           obj.statut, obj.get_statut_display())

    @admin.display(description='Compte donneur', boolean=True)
    def compte(self, obj):
        try:
            return obj.donneur is not None
        except ObjectDoesNotExist:
            return False

    # ---------- fiche ----------
    def has_add_permission(self, request):
        return False        # les candidatures viennent du formulaire du site

    def get_readonly_fields(self, request, obj=None):
        lecture = self.CHAMPS_EN_LECTURE
        # Le motif du refus ne se saisit que tant que la candidature est en attente
        if obj is not None and obj.statut != Candidature.Statut.EN_ATTENTE:
            lecture += ('motif_refus',)
        return lecture

    def change_view(self, request, object_id, form_url='', extra_context=None):
        extra_context = dict(extra_context or {})
        obj = self.get_object(request, object_id)
        if obj is not None:
            peut_modifier = self.has_change_permission(request, obj)
            extra_context.update({
                'show_save': False,
                'show_save_and_continue': False,
                'peut_decider': peut_modifier and obj.statut == Candidature.Statut.EN_ATTENTE,
                'peut_envoyer': peut_modifier and obj.statut == Candidature.Statut.ACCEPTEE,
                'compte_existe': self.compte(obj),
            })
        return super().change_view(request, object_id, form_url, extra_context)

    @admin.display(description='Carte CIN – recto')
    def apercu_cin_recto(self, obj):
        return self._apercu(obj, 'recto')

    @admin.display(description='Carte CIN – verso')
    def apercu_cin_verso(self, obj):
        return self._apercu(obj, 'verso')

    def _apercu(self, obj, cote):
        fichier = obj.cin_recto if cote == 'recto' else obj.cin_verso
        if not fichier:
            return '—'
        url = reverse('admin:candidatures_candidature_cin', args=[obj.pk, cote])
        return format_html(
            '<a href="{0}" target="_blank" rel="noopener">'
            '<img src="{0}" alt="Carte CIN ({1})" class="apercu-cin"></a>', url, cote)

    # ---------- images CIN : privées, visibles par l'administration seulement ----------
    def get_urls(self):
        return [
            path('<path:object_id>/cin/<str:cote>/',
                 self.admin_site.admin_view(self.cin_view),
                 name='candidatures_candidature_cin'),
        ] + super().get_urls()

    def cin_view(self, request, object_id, cote):
        obj = self.get_object(request, object_id)
        if obj is None:
            raise Http404
        if not self.has_view_or_change_permission(request, obj):
            raise PermissionDenied
        if cote not in ('recto', 'verso'):
            raise Http404
        fichier = obj.cin_recto if cote == 'recto' else obj.cin_verso
        if not fichier:
            raise Http404
        reponse = FileResponse(
            fichier.open('rb'),
            content_type=mimetypes.guess_type(fichier.name)[0] or 'application/octet-stream')
        reponse['Cache-Control'] = 'private, no-store'
        return reponse

    # ---------- décisions (boutons de la fiche) ----------
    def response_change(self, request, obj):
        retour = HttpResponseRedirect(request.get_full_path())
        if '_accepter' in request.POST:
            self._accepter(request, obj)
            return retour
        if '_refuser' in request.POST:
            self._refuser(request, obj)
            return retour
        if '_envoyer' in request.POST:
            self._envoyer(request, obj)
            return retour
        return super().response_change(request, obj)

    def _decider(self, request, obj, statut, **champs):
        """Passe la candidature de « en attente » à une décision (sans écraser une décision déjà prise)."""
        modifiees = Candidature.objects.filter(
            pk=obj.pk, statut=Candidature.Statut.EN_ATTENTE).update(
            statut=statut, date_decision=timezone.now(), traitee_par=request.user, **champs)
        if not modifiees:
            self.message_user(request, 'Cette candidature a déjà été traitée.', messages.ERROR)
        return bool(modifiees)

    def _accepter(self, request, obj):
        if self._decider(request, obj, Candidature.Statut.ACCEPTEE):
            self.log_change(request, obj, 'Candidature acceptée.')
            self.message_user(
                request,
                f'Candidature de {obj.prenom} {obj.nom} acceptée. '
                'Cliquez sur « Créer le compte et envoyer les identifiants » pour l’informer.',
                messages.SUCCESS)

    def _refuser(self, request, obj):
        motif = obj.motif_refus.strip()[:500]
        if self._decider(request, obj, Candidature.Statut.REFUSEE, motif_refus=motif):
            self.log_change(request, obj, 'Candidature refusée.')
            self.message_user(
                request, f'Candidature de {obj.prenom} {obj.nom} refusée.', messages.SUCCESS)

    def _envoyer(self, request, obj):
        succes, message = envoyer_identifiants(request, obj)
        if succes:
            self.log_change(request, obj, 'Compte donneur créé / identifiants envoyés.')
        self.message_user(request, message, messages.SUCCESS if succes else messages.ERROR)

    # ---------- actions groupées (liste) ----------
    @admin.action(description='Accepter les candidatures sélectionnées (en attente)', permissions=['change'])
    def accepter_candidatures(self, request, queryset):
        nombre = 0
        for obj in queryset.filter(statut=Candidature.Statut.EN_ATTENTE):
            if self._decider(request, obj, Candidature.Statut.ACCEPTEE):
                self.log_change(request, obj, 'Candidature acceptée.')
                nombre += 1
        self.message_user(request, f'{nombre} candidature(s) acceptée(s).', messages.SUCCESS)

    @admin.action(description='Créer les comptes donneurs et envoyer les identifiants (acceptées sans compte)',
                  permissions=['change'])
    def creer_comptes_donneurs(self, request, queryset):
        crees = 0
        for obj in queryset.filter(statut=Candidature.Statut.ACCEPTEE, donneur__isnull=True):
            succes, message = envoyer_identifiants(request, obj)
            if succes:
                self.log_change(request, obj, 'Compte donneur créé / identifiants envoyés.')
                crees += 1
            else:
                self.message_user(request, message, messages.ERROR)
        self.message_user(request, f'{crees} compte(s) créé(s) et identifiants envoyés.', messages.SUCCESS)

    # ---------- suppression : les images CIN sont effacées avec la candidature ----------
    def delete_model(self, request, obj):
        fichiers = [obj.cin_recto, obj.cin_verso]
        super().delete_model(request, obj)
        transaction.on_commit(lambda: [f.delete(save=False) for f in fichiers if f])

    def delete_queryset(self, request, queryset):
        fichiers = [f for c in queryset for f in (c.cin_recto, c.cin_verso) if f]
        super().delete_queryset(request, queryset)
        transaction.on_commit(lambda: [f.delete(save=False) for f in fichiers])