from django.contrib import admin

from .models import AgentCentre, BesoinSang, Centre


@admin.register(Centre)
class CentreAdmin(admin.ModelAdmin):
    list_display = ('nom', 'ville', 'adresse', 'telephone', 'actif')
    list_filter = ('ville', 'actif')
    list_editable = ('actif',)
    search_fields = ('nom', 'ville', 'adresse')


@admin.register(AgentCentre)
class AgentCentreAdmin(admin.ModelAdmin):
    list_display = ('utilisateur', 'centre')
    list_filter = ('centre',)
    search_fields = ('utilisateur__username', 'centre__nom')
    autocomplete_fields = ('utilisateur',)


@admin.register(BesoinSang)
class BesoinSangAdmin(admin.ModelAdmin):
    list_display = ('titre', 'centre', 'groupe_sanguin', 'urgence', 'date_limite', 'actif')
    list_filter = ('urgence', 'actif', 'centre')
    search_fields = ('titre', 'message')