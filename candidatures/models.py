import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.validators import (
    FileExtensionValidator, MaxValueValidator, MinValueValidator, RegexValidator,
)
from django.db import models


def stockage_prive():
    """Dossier PRIVÉ pour les cartes CIN : aucune adresse web n'y donne accès."""
    return FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT)


def chemin_cin(instance, nom_fichier):
    """Renomme le fichier avec un identifiant aléatoire (pas de nom de personne)."""
    extension = nom_fichier.rsplit('.', 1)[-1].lower()
    return f'cin/{uuid.uuid4().hex}.{extension}'


class Candidature(models.Model):
    """Demande d'un visiteur qui souhaite devenir donneur de sang."""

    class Statut(models.TextChoices):
        EN_ATTENTE = 'en_attente', 'En attente'
        ACCEPTEE = 'acceptee', 'Acceptée'
        REFUSEE = 'refusee', 'Refusée'

    SEXES = [('Femme', 'Femme'), ('Homme', 'Homme')]
    GROUPES = [(g, g) for g in ('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-')]

    # --- Identité et contact ---
    nom = models.CharField('Nom', max_length=100)
    prenom = models.CharField('Prénom', max_length=100)
    date_naissance = models.DateField('Date de naissance')
    sexe = models.CharField('Sexe', max_length=5, choices=SEXES)
    cin = models.CharField(
        'N° de CIN', max_length=8,
        validators=[RegexValidator(r'^\d{8}$', 'Le CIN doit contenir 8 chiffres.')],
    )
    telephone = models.CharField(
        'Téléphone', max_length=20,
        validators=[RegexValidator(
            r'^(\+216\s?)?\d{2}\s?\d{3}\s?\d{3}$', 'Numéro de téléphone invalide.')],
    )
    email = models.EmailField('Email')
    ville = models.CharField('Ville', max_length=100)

    # --- Informations pour le don ---
    groupe_sanguin = models.CharField(
        'Groupe sanguin', max_length=3, choices=GROUPES, blank=True)
    poids = models.PositiveSmallIntegerField(
        'Poids (kg)',
        validators=[
            MinValueValidator(50, 'Un poids minimum de 50 kg est requis pour donner.'),
            MaxValueValidator(200),
        ],
    )
    sante = models.BooleanField(
        'Aucune maladie chronique grave ni traitement en cours', default=False)
    consentement = models.BooleanField(
        'Consentement au traitement des informations', default=False)

    # --- Carte CIN (stockage privé) ---
    cin_recto = models.ImageField(
        'Carte CIN – recto', upload_to=chemin_cin, storage=stockage_prive,
        validators=[FileExtensionValidator(['jpg', 'jpeg', 'png'])])
    cin_verso = models.ImageField(
        'Carte CIN – verso', upload_to=chemin_cin, storage=stockage_prive,
        validators=[FileExtensionValidator(['jpg', 'jpeg', 'png'])])

    # --- Suivi ---
    statut = models.CharField(
        'Statut', max_length=12, choices=Statut.choices, default=Statut.EN_ATTENTE)
    date_creation = models.DateTimeField('Date de la candidature', auto_now_add=True)
    motif_refus = models.TextField('Motif du refus', blank=True, default='')
    date_decision = models.DateTimeField('Date de la décision', null=True, blank=True)
    traitee_par = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='candidatures_traitees',
        verbose_name='Traitée par')

    class Meta:
        ordering = ['-date_creation']
        verbose_name = 'candidature'
        verbose_name_plural = 'candidatures'

    def __str__(self):
        return f'{self.prenom} {self.nom} ({self.get_statut_display()})'