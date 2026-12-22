from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html, format_html_join

from gestion.services import envoyer_identifiants

from .models import (
    DemandeDon, DemandeModification, DemandeProfil, Donneur, RendezVous,
)


class RendezVousInline(admin.TabularInline):
    """Rendez-vous du donneur, affichés en lecture seule sur sa fiche."""
    model = RendezVous
    extra = 0
    can_delete = False
    show_change_link = True
    fields = ('date_heure', 'centre', 'statut')
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Donneur)
class DonneurAdmin(admin.ModelAdmin):
    list_display = ('nom', 'identifiant', 'ville', 'groupe', 'nb_dons', 'mot_de_passe_temporaire',
                    'date_creation')
    list_display_links = ('nom',)
    list_filter = ('candidature__groupe_sanguin', 'candidature__ville', 'mot_de_passe_temporaire')
    search_fields = ('candidature__nom', 'candidature__prenom', 'candidature__cin',
                     'candidature__email', 'utilisateur__username')
    inlines = [RendezVousInline]
    actions = ['renvoyer_identifiants']
    fields = ('utilisateur', 'candidature_lien', 'mot_de_passe_temporaire', 'date_creation')
    readonly_fields = fields

    def get_queryset(self, request):
        return (super().get_queryset(request)
                .select_related('utilisateur', 'candidature')
                .annotate(dons=Count('rendez_vous', filter=Q(rendez_vous__statut=RendezVous.Statut.EFFECTUE))))

    def has_add_permission(self, request):
        return False        # les comptes sont créés depuis les candidatures acceptées

    @admin.display(description='Donneur', ordering='candidature__nom')
    def nom(self, obj):
        return f'{obj.candidature.prenom} {obj.candidature.nom.upper()}'

    @admin.display(description='Identifiant (CIN)', ordering='utilisateur__username')
    def identifiant(self, obj):
        return obj.utilisateur.username

    @admin.display(description='Ville', ordering='candidature__ville')
    def ville(self, obj):
        return obj.candidature.ville

    @admin.display(description='Groupe', ordering='candidature__groupe_sanguin')
    def groupe(self, obj):
        return obj.candidature.groupe_sanguin or '—'

    @admin.display(description='Dons effectués', ordering='dons')
    def nb_dons(self, obj):
        return obj.dons

    @admin.display(description='Candidature')
    def candidature_lien(self, obj):
        url = reverse('admin:candidatures_candidature_change', args=[obj.candidature_id])
        return format_html('<a href="{}">{}</a>', url, obj.candidature)

    @admin.action(description='Renvoyer les identifiants (nouveau mot de passe temporaire)',
                  permissions=['change'])
    def renvoyer_identifiants(self, request, queryset):
        for donneur in queryset.select_related('candidature'):
            succes, message = envoyer_identifiants(request, donneur.candidature)
            self.message_user(request, message, messages.SUCCESS if succes else messages.ERROR)


@admin.register(RendezVous)
class RendezVousAdmin(admin.ModelAdmin):
    list_display = ('donneur', 'centre', 'date_heure', 'statut')
    list_filter = ('statut', 'centre')
    search_fields = ('donneur__candidature__nom', 'donneur__candidature__prenom',
                     'donneur__candidature__cin')
    date_hierarchy = 'date_heure'
    list_select_related = ('donneur__candidature', 'centre')


@admin.register(DemandeModification)
class DemandeModificationAdmin(admin.ModelAdmin):
    list_display = ('rendez_vous', 'nouvelle_date', 'statut', 'date_demande')
    list_filter = ('statut',)
    readonly_fields = ('date_demande',)
    list_select_related = ('rendez_vous__donneur__candidature',)


@admin.register(DemandeDon)
class DemandeDonAdmin(admin.ModelAdmin):
    """Historique des demandes de don : elles sont traitées par les centres."""
    list_display = ('donneur', 'centre', 'date_souhaitee', 'statut', 'date_demande')
    list_filter = ('statut', 'centre')
    search_fields = ('donneur__candidature__nom', 'donneur__candidature__prenom',
                     'donneur__candidature__cin')
    date_hierarchy = 'date_demande'
    list_select_related = ('donneur__candidature', 'centre')
    readonly_fields = ('donneur', 'centre', 'besoin', 'date_souhaitee', 'statut', 'date_demande',
                       'reponse', 'date_reponse', 'rendez_vous')

    def has_add_permission(self, request):
        return False


@admin.register(DemandeProfil)
class DemandeProfilAdmin(admin.ModelAdmin):
    """Demandes de modification des informations d'un donneur : l'administrateur décide."""
    list_display = ('donneur', 'champs', 'statut_badge', 'date_demande')
    list_filter = ('statut',)
    search_fields = ('donneur__candidature__nom', 'donneur__candidature__prenom',
                     'donneur__candidature__cin')
    list_select_related = ('donneur__candidature',)
    change_form_template = 'admin/donneurs/demandeprofil/change_form.html'
    fields = ('donneur', 'motif', 'changements_lisibles', 'statut', 'date_demande', 'reponse',
              'date_reponse')
    CHAMPS_EN_LECTURE = ('donneur', 'motif', 'changements_lisibles', 'statut', 'date_demande',
                         'date_reponse')

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        lecture = self.CHAMPS_EN_LECTURE
        if obj is not None and obj.statut != DemandeProfil.Statut.EN_ATTENTE:
            lecture += ('reponse',)
        return lecture

    @admin.display(description='Informations concernées')
    def champs(self, obj):
        return ', '.join(libelle for libelle, _, _ in obj.lignes)

    @admin.display(description='Statut', ordering='statut')
    def statut_badge(self, obj):
        return format_html('<span class="badge badge-{}">{}</span>',
                           obj.statut, obj.get_statut_display())

    @admin.display(description='Changements demandés')
    def changements_lisibles(self, obj):
        lignes = format_html_join(
            '', '<tr><th>{}</th><td>{}</td><td class="nouveau">{}</td></tr>', obj.lignes)
        return format_html(
            '<table class="tableau-changements"><thead><tr><th>Information</th>'
            '<th>Actuellement</th><th>Demandé</th></tr></thead><tbody>{}</tbody></table>', lignes)

    def change_view(self, request, object_id, form_url='', extra_context=None):
        extra_context = dict(extra_context or {})
        obj = self.get_object(request, object_id)
        if obj is not None:
            extra_context.update({
                'show_save': False,
                'show_save_and_continue': False,
                'peut_decider': (self.has_change_permission(request, obj)
                                 and obj.statut == DemandeProfil.Statut.EN_ATTENTE),
            })
        return super().change_view(request, object_id, form_url, extra_context)

    def response_change(self, request, obj):
        if '_accepter' in request.POST:
            self._accepter(request, obj)
            return HttpResponseRedirect(request.get_full_path())
        if '_refuser' in request.POST:
            self._refuser(request, obj)
            return HttpResponseRedirect(request.get_full_path())
        return super().response_change(request, obj)

    def _accepter(self, request, obj):
        try:
            with transaction.atomic():
                demande = DemandeProfil.objects.select_for_update().get(pk=obj.pk)
                if demande.statut != DemandeProfil.Statut.EN_ATTENTE:
                    self.message_user(request, 'Cette demande a déjà été traitée.', messages.ERROR)
                    return
                demande.appliquer()
                demande.statut = DemandeProfil.Statut.ACCEPTEE
                demande.reponse = obj.reponse.strip()[:500]
                demande.date_reponse = timezone.now()
                demande.save()
        except ValidationError as erreur:
            self.message_user(
                request, 'Impossible d’appliquer ces changements : ' + ' '.join(erreur.messages),
                messages.ERROR)
            return
        self.log_change(request, obj, 'Modifications appliquées au profil du donneur.')
        self.message_user(
            request, 'Les modifications ont été appliquées au profil du donneur.', messages.SUCCESS)

    def _refuser(self, request, obj):
        reponse = obj.reponse.strip()[:500]
        if len(reponse) < 3:
            self.message_user(
                request, 'Expliquez brièvement la raison du refus dans le champ « Réponse ».',
                messages.ERROR)
            return
        modifiees = DemandeProfil.objects.filter(
            pk=obj.pk, statut=DemandeProfil.Statut.EN_ATTENTE).update(
            statut=DemandeProfil.Statut.REFUSEE, reponse=reponse, date_reponse=timezone.now())
        if not modifiees:
            self.message_user(request, 'Cette demande a déjà été traitée.', messages.ERROR)
            return
        self.log_change(request, obj, 'Demande refusée.')
        self.message_user(request, 'La demande a été refusée.', messages.SUCCESS)