from datetime import date, timedelta

from django import forms
from django.core.validators import RegexValidator
from django.utils import timezone

from candidatures.models import Candidature

from .models import CHAMPS_PROFIL, DemandeModification, RendezVous


class DemandeModificationForm(forms.ModelForm):
    """Demande de changement de date : validation côté serveur."""

    class Meta:
        model = DemandeModification
        fields = ['nouvelle_date', 'motif']

    def clean_nouvelle_date(self):
        nouvelle = self.cleaned_data['nouvelle_date']
        if nouvelle <= date.today():
            raise forms.ValidationError('Choisissez une date à partir de demain.')
        return nouvelle

    def clean_motif(self):
        motif = self.cleaned_data['motif'].strip()
        if len(motif) < 5:
            raise forms.ValidationError('Expliquez brièvement la raison de la demande.')
        if len(motif) > 500:
            raise forms.ValidationError('Le motif ne doit pas dépasser 500 caractères.')
        return motif


# Délai minimal entre deux dons de sang total (en semaines), selon le sexe
INTERVALLE_SEMAINES = {'Homme': 8, 'Femme': 12}


class DemandeDonForm(forms.Form):
    """Le donneur choisit la date à laquelle il propose de donner son sang."""

    date_souhaitee = forms.DateField(
        label='Date souhaitée',
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
        error_messages={'required': 'Choisissez une date.', 'invalid': 'Date invalide.'})

    def __init__(self, *args, donneur, besoin, **kwargs):
        super().__init__(*args, **kwargs)
        self.donneur = donneur
        self.besoin = besoin

    def clean_date_souhaitee(self):
        jour = self.cleaned_data['date_souhaitee']
        aujourdhui = timezone.localdate()

        if jour <= aujourdhui:
            raise forms.ValidationError('Choisissez une date à partir de demain.')
        if jour > aujourdhui + timedelta(days=90):
            raise forms.ValidationError('Choisissez une date dans les 3 mois à venir.')
        if self.besoin.date_limite and jour > self.besoin.date_limite:
            raise forms.ValidationError(
                f'Cette publication est valable jusqu’au {self.besoin.date_limite:%d/%m/%Y}.')

        # Respect du délai entre deux dons
        dernier = (self.donneur.rendez_vous
                   .filter(statut=RendezVous.Statut.EFFECTUE)
                   .order_by('-date_heure').first())
        if dernier:
            semaines = INTERVALLE_SEMAINES.get(self.donneur.candidature.sexe, 12)
            possible = timezone.localtime(dernier.date_heure).date() + timedelta(weeks=semaines)
            if jour < possible:
                raise forms.ValidationError(
                    f'Votre dernier don date du {timezone.localtime(dernier.date_heure):%d/%m/%Y}. '
                    f'Le prochain est possible à partir du {possible:%d/%m/%Y}.')
        return jour


class DemandeProfilForm(forms.Form):
    """Demande de modification des informations du profil (validée par l'administrateur)."""

    motif = forms.CharField(
        label='Motif de la demande', min_length=5, max_length=500,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'maxlength': 500}),
        error_messages={'required': 'Indiquez le motif de votre demande.',
                        'min_length': 'Indiquez le motif de votre demande (5 caractères minimum).'})

    def __init__(self, *args, candidature, **kwargs):
        super().__init__(*args, **kwargs)
        self.candidature = candidature
        self.changements = {}

        champs = {}
        for nom in CHAMPS_PROFIL:
            # Les champs reprennent les règles du modèle (téléphone, email, groupe…)
            champ_modele = Candidature._meta.get_field(nom)
            champ = champ_modele.formfield()
            # Un formulaire simple ne reprend pas les validateurs du modèle (ex. téléphone)
            champ.validators.extend(
                v for v in champ_modele.validators if isinstance(v, RegexValidator))
            if isinstance(champ.widget, forms.Select):
                champ.widget.attrs['class'] = 'form-select'
            else:
                champ.widget.attrs['class'] = 'form-control'
            if nom == 'date_naissance':
                champ.widget = forms.DateInput(
                    attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d')
            if nom == 'groupe_sanguin':
                champ.choices = [('', 'Non renseigné')] + list(Candidature.GROUPES)
            self.initial[nom] = getattr(candidature, nom)
            champs[nom] = champ
        # Les informations d'abord, le motif en dernier
        motif = self.fields.pop('motif')
        self.fields.update(champs)
        self.fields['motif'] = motif

    def clean_date_naissance(self):
        naissance = self.cleaned_data['date_naissance']
        aujourdhui = date.today()
        age = aujourdhui.year - naissance.year - (
            (aujourdhui.month, aujourdhui.day) < (naissance.month, naissance.day))
        if age < 18 or age > 65:
            raise forms.ValidationError('Il faut avoir entre 18 et 65 ans pour donner son sang.')
        return naissance

    @staticmethod
    def _texte(valeur):
        if isinstance(valeur, date):
            return valeur.isoformat()
        return str(valeur or '').strip()

    def clean(self):
        donnees = super().clean()
        if self.errors:
            return donnees
        for nom in CHAMPS_PROFIL:
            avant = self._texte(getattr(self.candidature, nom))
            apres = self._texte(donnees.get(nom))
            if avant != apres:
                self.changements[nom] = {'avant': avant, 'apres': apres}
        if not self.changements:
            raise forms.ValidationError('Modifiez au moins une information avant d’envoyer la demande.')
        return donnees