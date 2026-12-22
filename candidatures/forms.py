from datetime import date

from django import forms

from .models import Candidature

TAILLE_MAX = 5 * 1024 * 1024   # 5 Mo par image
FORMATS_OK = ('JPEG', 'PNG')


class CandidatureForm(forms.ModelForm):
    """Formulaire « Candidater » : la vraie validation se fait ici, côté serveur."""

    class Meta:
        model = Candidature
        fields = [
            'nom', 'prenom', 'date_naissance', 'sexe', 'cin', 'telephone',
            'email', 'ville', 'groupe_sanguin', 'poids', 'sante',
            'consentement', 'cin_recto', 'cin_verso',
        ]

    def clean_date_naissance(self):
        naissance = self.cleaned_data['date_naissance']
        aujourdhui = date.today()
        age = aujourdhui.year - naissance.year - (
            (aujourdhui.month, aujourdhui.day) < (naissance.month, naissance.day))
        if age < 18 or age > 65:
            raise forms.ValidationError(
                'Vous devez avoir entre 18 et 65 ans pour candidater.')
        return naissance

    def clean_cin(self):
        cin = self.cleaned_data['cin']
        deja = Candidature.objects.filter(cin=cin).exclude(
            statut=Candidature.Statut.REFUSEE)
        if deja.exists():
            raise forms.ValidationError(
                'Une candidature existe déjà pour ce numéro de CIN.')
        return cin

    def clean_consentement(self):
        if not self.cleaned_data['consentement']:
            raise forms.ValidationError(
                'Vous devez accepter le traitement de vos informations.')
        return True

    def _verifier_image(self, champ):
        fichier = self.cleaned_data[champ]
        if fichier.size > TAILLE_MAX:
            raise forms.ValidationError("L'image ne doit pas dépasser 5 Mo.")
        # Django a déjà vérifié avec Pillow que le contenu est une vraie image.
        image = getattr(fichier, 'image', None)
        if image is None or image.format not in FORMATS_OK:
            raise forms.ValidationError("L'image doit être au format JPG ou PNG.")
        return fichier

    def clean_cin_recto(self):
        return self._verifier_image('cin_recto')

    def clean_cin_verso(self):
        return self._verifier_image('cin_verso')