from django.conf import settings
from django.db import models
from django.utils import timezone

from candidatures.models import Candidature


class Centre(models.Model):
    """Centre de transfusion sanguine."""

    nom = models.CharField('Nom', max_length=150)
    ville = models.CharField('Ville', max_length=100)
    adresse = models.CharField('Adresse', max_length=255)
    telephone = models.CharField('Téléphone', max_length=20, blank=True)
    horaires = models.CharField(
        'Horaires', max_length=150, blank=True,
        help_text='Exemple : lun. à sam., 8h–16h')
    actif = models.BooleanField('Centre actif', default=True)

    class Meta:
        ordering = ['ville', 'nom']
        verbose_name = 'centre'
        verbose_name_plural = 'centres'

    def __str__(self):
        return f'{self.nom} ({self.ville})'


class AgentCentre(models.Model):
    """Compte d'un agent d'un centre : relie un utilisateur à son centre."""

    utilisateur = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='agent_centre', verbose_name='Compte utilisateur')
    centre = models.ForeignKey(
        Centre, on_delete=models.CASCADE, related_name='agents',
        verbose_name='Centre')

    class Meta:
        verbose_name = 'agent de centre'
        verbose_name_plural = 'agents de centre'

    def __str__(self):
        return f'{self.utilisateur.get_username()} – {self.centre.nom}'


class BesoinSangQuerySet(models.QuerySet):
    def en_cours(self):
        """Besoins publiés, non clôturés et dont la date limite n'est pas dépassée."""
        aujourdhui = timezone.localdate()
        return self.filter(actif=True).filter(
            models.Q(date_limite__isnull=True) | models.Q(date_limite__gte=aujourdhui))

    def par_priorite(self):
        """Les besoins critiques d'abord, puis urgents, puis les plus récents."""
        return self.annotate(priorite=models.Case(
            models.When(urgence='critique', then=0),
            models.When(urgence='urgente', then=1),
            default=2, output_field=models.IntegerField(),
        )).order_by('priorite', '-date_publication')


class BesoinSang(models.Model):
    """Publication d'un centre : un besoin en sang, visible par les donneurs."""

    class Urgence(models.TextChoices):
        NORMALE = 'normale', 'Normale'
        URGENTE = 'urgente', 'Urgente'
        CRITIQUE = 'critique', 'Critique'

    centre = models.ForeignKey(
        Centre, on_delete=models.CASCADE, related_name='besoins', verbose_name='Centre')
    titre = models.CharField('Titre', max_length=120)
    groupe_sanguin = models.CharField(
        'Groupe sanguin recherché', max_length=3, choices=Candidature.GROUPES, blank=True,
        help_text='Laissez vide si tous les groupes sont recherchés.')
    urgence = models.CharField(
        'Urgence', max_length=10, choices=Urgence.choices, default=Urgence.NORMALE)
    message = models.TextField('Message', max_length=1000)
    date_limite = models.DateField('Valable jusqu’au', null=True, blank=True)
    actif = models.BooleanField('Publication active', default=True)
    date_publication = models.DateTimeField('Publié le', auto_now_add=True)

    objects = BesoinSangQuerySet.as_manager()

    class Meta:
        ordering = ['-date_publication']
        verbose_name = 'besoin en sang'
        verbose_name_plural = 'besoins en sang'

    def __str__(self):
        return f'{self.titre} – {self.centre.nom}'

    @property
    def expire(self):
        return self.date_limite is not None and self.date_limite < timezone.localdate()

    @property
    def en_cours(self):
        return self.actif and not self.expire

    @property
    def statut_libelle(self):
        if not self.actif:
            return 'Clôturé'
        return 'Expiré' if self.expire else 'En cours'

    def concerne(self, groupe):
        """Vrai si ce besoin concerne un donneur du groupe indiqué."""
        return bool(groupe) and self.groupe_sanguin in ('', groupe)