from django import forms
from django.utils import timezone

from candidatures.models import Candidature
from donneurs.models import Donneur, RendezVous

from .models import BesoinSang


class RendezVousForm(forms.ModelForm):
    """Création d'un rendez-vous par un centre."""

    class Meta:
        model = RendezVous
        fields = ['donneur', 'date_heure']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['donneur'].queryset = (
            Donneur.objects.select_related('candidature')
            .order_by('candidature__nom', 'candidature__prenom'))

    def clean_date_heure(self):
        date_heure = self.cleaned_data['date_heure']
        if date_heure <= timezone.now():
            raise forms.ValidationError('Choisissez une date et une heure dans le futur.')
        return date_heure

    def clean(self):
        donneur = self.cleaned_data.get('donneur')
        if donneur and donneur.rendez_vous.filter(
                statut=RendezVous.Statut.PLANIFIE,
                date_heure__gt=timezone.now()).exists():
            raise forms.ValidationError('Ce donneur a déjà un rendez-vous planifié.')
        return self.cleaned_data


class AccepterDemandeForm(forms.Form):
    date_heure = forms.DateTimeField(label='Nouvelle date et heure')
    reponse = forms.CharField(label='Message au donneur', required=False, max_length=500)

    def clean_date_heure(self):
        date_heure = self.cleaned_data['date_heure']
        if date_heure <= timezone.now():
            raise forms.ValidationError('Choisissez une date et une heure dans le futur.')
        return date_heure


class RefuserDemandeForm(forms.Form):
    reponse = forms.CharField(
        label='Réponse au donneur', min_length=3, max_length=500,
        error_messages={'required': 'Expliquez brièvement la raison du refus.',
                        'min_length': 'Expliquez brièvement la raison du refus.'})


class BesoinSangForm(forms.ModelForm):
    """Publication d'un besoin en sang par un centre."""

    class Meta:
        model = BesoinSang
        fields = ['titre', 'groupe_sanguin', 'urgence', 'message', 'date_limite']
        widgets = {
            'titre': forms.TextInput(attrs={'class': 'form-control', 'maxlength': 120}),
            'groupe_sanguin': forms.Select(attrs={'class': 'form-select'}),
            'urgence': forms.Select(attrs={'class': 'form-select'}),
            'message': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'maxlength': 1000}),
            'date_limite': forms.DateInput(
                attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['groupe_sanguin'].choices = [('', 'Tous les groupes')] + list(Candidature.GROUPES)

    def clean_titre(self):
        titre = self.cleaned_data['titre'].strip()
        if len(titre) < 5:
            raise forms.ValidationError('Le titre doit contenir au moins 5 caractères.')
        return titre

    def clean_message(self):
        message = self.cleaned_data['message'].strip()
        if len(message) < 10:
            raise forms.ValidationError('Expliquez le besoin en quelques mots (10 caractères minimum).')
        return message

    def clean_date_limite(self):
        date_limite = self.cleaned_data['date_limite']
        if date_limite and date_limite < timezone.localdate():
            raise forms.ValidationError('La date limite ne peut pas être dans le passé.')
        return date_limite