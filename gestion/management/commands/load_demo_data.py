import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from candidatures.models import Candidature
from centres.models import AgentCentre, BesoinSang, Centre
from donneurs.models import DemandeModification, Donneur, RendezVous


class Command(BaseCommand):
    help = (
        'Ajoute des centres, agents, donneurs et rendez-vous fictifs '
        '(uniquement si DEBUG=True).'
    )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError(
                'Les données de démonstration sont interdites lorsque DEBUG=False.'
            )

        identifiants = []
        with transaction.atomic():
            tunis = self._centre(
                'Centre démo de Tunis', 'Tunis', identifiants)
            sfax = self._centre(
                'Centre démo de Sfax', 'Sfax', identifiants)

            donneur_tunis = self._donneur(
                '99990001', 'Sami', 'Démo', 'demo-donneur-tunis@example.test',
                'A+', tunis, identifiants)
            donneur_sfax = self._donneur(
                '99990002', 'Leila', 'Test', 'demo-donneur-sfax@example.test',
                'O+', sfax, identifiants)

            rendez_vous = self._rendez_vous(donneur_tunis, tunis)
            self._rendez_vous(donneur_sfax, sfax)
            DemandeModification.objects.get_or_create(
                rendez_vous=rendez_vous,
                statut=DemandeModification.Statut.EN_ATTENTE,
                defaults={
                    'nouvelle_date': timezone.localdate() + timedelta(days=14),
                    'motif': 'Indisponibilité pour cette date de démonstration.',
                },
            )

            self._besoins(tunis, sfax)

        self.stdout.write(self.style.SUCCESS(
            'Données fictives prêtes : 2 centres, 2 comptes agent et donneur, '
            '2 rendez-vous, 1 demande de modification et 3 besoins en sang.'
        ))
        if identifiants:
            self.stdout.write(
                'Mots de passe temporaires, affichés une seule fois :'
            )
            for username, password in identifiants:
                self.stdout.write(f'  {username} : {password}')
        else:
            self.stdout.write(
                'Les comptes de démonstration existaient déjà ; leurs mots de '
                'passe n’ont pas été modifiés.'
            )

    def _centre(self, nom, ville, identifiants):
        centre, _ = Centre.objects.get_or_create(
            nom=nom,
            ville=ville,
            defaults={
                'adresse': 'Adresse fictive de démonstration',
                'horaires': 'Lun. à ven., 8h–16h',
            },
        )
        if centre.adresse != 'Adresse fictive de démonstration':
            raise CommandError(
                f'Le centre "{nom}" existe déjà avec des données différentes.'
            )

        username = f'demo-agent-{ville.lower()}'
        utilisateur = self._utilisateur(
            username, f'{username}@example.test', 'Agent', ville, identifiants)
        agent, _ = AgentCentre.objects.get_or_create(
            utilisateur=utilisateur,
            defaults={'centre': centre},
        )
        if agent.centre_id != centre.pk:
            raise CommandError(f'Le compte "{username}" appartient à un autre centre.')
        return centre

    def _donneur(
        self, cin, prenom, nom, email, groupe_sanguin, centre, identifiants
    ):
        candidature, _ = Candidature.objects.get_or_create(
            cin=cin,
            defaults={
                'nom': nom,
                'prenom': prenom,
                'date_naissance': '1995-01-15',
                'sexe': 'Homme' if prenom == 'Sami' else 'Femme',
                'telephone': '00000000',
                'email': email,
                'ville': centre.ville,
                'groupe_sanguin': groupe_sanguin,
                'poids': 65,
                'sante': True,
                'consentement': True,
                'statut': Candidature.Statut.ACCEPTEE,
            },
        )
        if candidature.email != email:
            raise CommandError(
                f'Le CIN de démonstration {cin} existe déjà avec une autre adresse.'
            )

        utilisateur = self._utilisateur(
            cin, email, prenom, nom, identifiants)
        donneur, _ = Donneur.objects.get_or_create(
            candidature=candidature,
            defaults={'utilisateur': utilisateur},
        )
        if donneur.utilisateur_id != utilisateur.pk:
            raise CommandError(f'Le donneur de démonstration {cin} est déjà lié.')
        return donneur

    def _utilisateur(self, username, email, prenom, nom, identifiants):
        user_model = get_user_model()
        utilisateur, cree = user_model.objects.get_or_create(
            username=username,
            defaults={
                'email': email,
                'first_name': prenom,
                'last_name': nom,
            },
        )
        if utilisateur.email != email:
            raise CommandError(
                f'Le compte "{username}" existe déjà avec une autre adresse.'
            )
        if cree:
            mot_de_passe = secrets.token_urlsafe(18)
            utilisateur.set_password(mot_de_passe)
            utilisateur.save(update_fields=['password'])
            identifiants.append((username, mot_de_passe))
        return utilisateur

    def _rendez_vous(self, donneur, centre):
        rendez_vous = RendezVous.objects.filter(
            donneur=donneur,
            centre=centre,
            statut=RendezVous.Statut.PLANIFIE,
            date_heure__gte=timezone.now(),
        ).first()
        if rendez_vous is None:
            rendez_vous = RendezVous.objects.create(
                donneur=donneur,
                centre=centre,
                date_heure=timezone.now() + timedelta(days=7),
            )
        return rendez_vous

    def _besoins(self, tunis, sfax):
        """Quelques publications de démonstration (créées une seule fois)."""
        exemples = [
            (tunis, 'Besoin urgent de sang O-', 'O-', BesoinSang.Urgence.CRITIQUE,
             'Les stocks de O- sont très bas. Merci de vous présenter au centre dès que possible.'),
            (sfax, 'Collecte de sang cette semaine', '', BesoinSang.Urgence.NORMALE,
             'Tous les groupes sont les bienvenus pour la collecte de cette semaine.'),
            (tunis, 'Plaquettes recherchées (A+)', 'A+', BesoinSang.Urgence.URGENTE,
             'Nous recherchons des donneurs A+ pour un don de plaquettes. Contactez le centre.'),
        ]
        for centre, titre, groupe, urgence, message in exemples:
            BesoinSang.objects.get_or_create(
                centre=centre, titre=titre,
                defaults={'groupe_sanguin': groupe, 'urgence': urgence, 'message': message,
                          'date_limite': timezone.localdate() + timedelta(days=30)})