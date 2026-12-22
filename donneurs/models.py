from datetime import date

from django.conf import settings
from django.db import models
from django.utils import timezone


class Donneur(models.Model):
    """Compte donneur, créé par l'administrateur après l'acceptation d'une candidature."""

    utilisateur = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='donneur', verbose_name='Compte utilisateur')
    candidature = models.OneToOneField(
        'candidatures.Candidature', on_delete=models.PROTECT,
        related_name='donneur', verbose_name='Candidature')
    # Obligatoire à la première connexion (étape 6)
    mot_de_passe_temporaire = models.BooleanField('Mot de passe temporaire', default=True)
    date_creation = models.DateTimeField('Compte créé le', auto_now_add=True)

    class Meta:
        verbose_name = 'donneur'
        verbose_name_plural = 'donneurs'

    def __str__(self):
        return f'{self.candidature.prenom} {self.candidature.nom}'


class RendezVous(models.Model):
    """Rendez-vous de don, fixé par un centre de transfusion pour un donneur."""

    class Statut(models.TextChoices):
        PLANIFIE = 'planifie', 'Planifié'
        EFFECTUE = 'effectue', 'Effectué'
        ANNULE = 'annule', 'Annulé'

    donneur = models.ForeignKey(
        Donneur, on_delete=models.CASCADE, related_name='rendez_vous',
        verbose_name='Donneur')
    centre = models.ForeignKey(
        'centres.Centre', on_delete=models.PROTECT, related_name='rendez_vous',
        verbose_name='Centre')
    date_heure = models.DateTimeField('Date et heure')
    statut = models.CharField(
        'Statut', max_length=10, choices=Statut.choices, default=Statut.PLANIFIE)
    date_creation = models.DateTimeField('Créé le', auto_now_add=True)

    class Meta:
        ordering = ['date_heure']
        verbose_name = 'rendez-vous'
        verbose_name_plural = 'rendez-vous'

    def __str__(self):
        quand = timezone.localtime(self.date_heure).strftime('%d/%m/%Y %H:%M')
        return f'{self.donneur} – {quand}'

    @property
    def demande_en_attente(self):
        """Demande de modification en cours de traitement, s'il y en a une."""
        for demande in self.demandes.all():
            if demande.statut == DemandeModification.Statut.EN_ATTENTE:
                return demande
        return None

    @property
    def derniere_demande(self):
        """Demande de modification la plus récente (en attente ou traitée)."""
        return max(self.demandes.all(), key=lambda d: d.date_demande, default=None)

    @property
    def passe(self):
        """Vrai si la date du rendez-vous est dépassée."""
        return self.date_heure <= timezone.now()

    @property
    def modifiable(self):
        """Le donneur peut demander une nouvelle date tant que le rendez-vous est « planifié »
        (même si sa date est passée sans que le centre l'ait clôturé) et qu'aucune demande
        n'est déjà en attente."""
        return (self.statut == self.Statut.PLANIFIE
                and self.demande_en_attente is None)


class DemandeModification(models.Model):
    """Demande du donneur pour changer la date d'un rendez-vous."""

    class Statut(models.TextChoices):
        EN_ATTENTE = 'en_attente', 'En attente'
        ACCEPTEE = 'acceptee', 'Acceptée'
        REFUSEE = 'refusee', 'Refusée'

    rendez_vous = models.ForeignKey(
        RendezVous, on_delete=models.CASCADE, related_name='demandes',
        verbose_name='Rendez-vous')
    nouvelle_date = models.DateField('Nouvelle date souhaitée')
    motif = models.TextField('Motif')
    statut = models.CharField(
        'Statut', max_length=10, choices=Statut.choices, default=Statut.EN_ATTENTE)
    date_demande = models.DateTimeField('Demande envoyée le', auto_now_add=True)
    # Renseignés lors du traitement par le centre (étape 8)
    reponse = models.TextField('Réponse du centre', blank=True, default='')
    date_reponse = models.DateTimeField('Réponse donnée le', null=True, blank=True)

    class Meta:
        ordering = ['-date_demande']
        verbose_name = 'demande de modification'
        verbose_name_plural = 'demandes de modification'

    def __str__(self):
        return f'{self.rendez_vous} → {self.nouvelle_date:%d/%m/%Y} ({self.get_statut_display()})'


class DemandeDon(models.Model):
    """Le donneur répond à un besoin en sang en proposant une date de don au centre qui publie."""

    class Statut(models.TextChoices):
        EN_ATTENTE = 'en_attente', 'En attente'
        ACCEPTEE = 'acceptee', 'Acceptée'
        REFUSEE = 'refusee', 'Refusée'
        ANNULEE = 'annulee', 'Annulée'

    donneur = models.ForeignKey(
        Donneur, on_delete=models.CASCADE, related_name='demandes_don', verbose_name='Donneur')
    centre = models.ForeignKey(
        'centres.Centre', on_delete=models.PROTECT, related_name='demandes_don',
        verbose_name='Centre')
    besoin = models.ForeignKey(
        'centres.BesoinSang', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='demandes_don', verbose_name='Publication')
    date_souhaitee = models.DateField('Date souhaitée')
    statut = models.CharField(
        'Statut', max_length=12, choices=Statut.choices, default=Statut.EN_ATTENTE)
    date_demande = models.DateTimeField('Demande envoyée le', auto_now_add=True)
    reponse = models.TextField('Réponse du centre', blank=True, default='')
    date_reponse = models.DateTimeField('Réponse le', null=True, blank=True)
    rendez_vous = models.OneToOneField(
        RendezVous, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='demande_don', verbose_name='Rendez-vous créé')

    class Meta:
        ordering = ['-date_demande']
        verbose_name = 'demande de don'
        verbose_name_plural = 'demandes de don'

    def __str__(self):
        return f'{self.donneur} – {self.centre.nom} le {self.date_souhaitee:%d/%m/%Y}'


# Informations que le donneur peut demander à modifier, et leur libellé
LIBELLES_PROFIL = {
    'prenom': 'Prénom',
    'nom': 'Nom',
    'date_naissance': 'Date de naissance',
    'groupe_sanguin': 'Groupe sanguin',
    'ville': 'Ville',
    'telephone': 'Téléphone',
    'email': 'Email',
}
CHAMPS_PROFIL = list(LIBELLES_PROFIL)


class DemandeProfil(models.Model):
    """Demande de modification des données du profil, à valider par l'administrateur."""

    class Statut(models.TextChoices):
        EN_ATTENTE = 'en_attente', 'En attente'
        ACCEPTEE = 'acceptee', 'Acceptée'
        REFUSEE = 'refusee', 'Refusée'

    donneur = models.ForeignKey(
        Donneur, on_delete=models.CASCADE, related_name='demandes_profil', verbose_name='Donneur')
    # {champ: {'avant': valeur actuelle, 'apres': valeur demandée}} (valeurs en texte)
    changements = models.JSONField('Changements demandés', default=dict)
    motif = models.TextField('Motif de la demande', max_length=500)
    statut = models.CharField(
        'Statut', max_length=12, choices=Statut.choices, default=Statut.EN_ATTENTE)
    date_demande = models.DateTimeField('Demande envoyée le', auto_now_add=True)
    reponse = models.TextField('Réponse de l’administrateur', blank=True, default='')
    date_reponse = models.DateTimeField('Réponse le', null=True, blank=True)

    class Meta:
        ordering = ['-date_demande']
        verbose_name = 'demande de modification du profil'
        verbose_name_plural = 'demandes de modification du profil'

    def __str__(self):
        return f'Modification du profil de {self.donneur} ({self.get_statut_display()})'

    @staticmethod
    def _afficher(champ, valeur):
        if not valeur:
            return 'Non renseigné'
        if champ == 'date_naissance':
            return date.fromisoformat(valeur).strftime('%d/%m/%Y')
        return valeur

    @property
    def lignes(self):
        """Lignes « libellé, avant, après » prêtes à afficher."""
        return [
            (LIBELLES_PROFIL[champ],
             self._afficher(champ, self.changements[champ]['avant']),
             self._afficher(champ, self.changements[champ]['apres']))
            for champ in CHAMPS_PROFIL if champ in self.changements
        ]

    def appliquer(self):
        """Applique les changements à la candidature (et à l'email du compte)."""
        candidature = self.donneur.candidature
        for champ, valeurs in self.changements.items():
            valeur = valeurs['apres']
            if champ == 'date_naissance':
                valeur = date.fromisoformat(valeur)
            setattr(candidature, champ, valeur)
        # On ne valide que les champs modifiés (les images CIN, etc. sont laissées de côté)
        exclure = [f.name for f in candidature._meta.fields if f.name not in self.changements]
        candidature.full_clean(exclude=exclure)
        candidature.save(update_fields=list(self.changements))
        if 'email' in self.changements:
            utilisateur = self.donneur.utilisateur
            utilisateur.email = candidature.email
            utilisateur.save(update_fields=['email'])