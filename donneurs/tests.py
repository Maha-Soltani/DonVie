from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from candidatures.models import Candidature
from centres.models import BesoinSang, Centre

from .models import DemandeModification, Donneur, RendezVous


class DonneurTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username='donneur1', password='Test-password-123')
        self.other_user = user_model.objects.create_user(
            username='donneur2', password='Test-password-123')
        self.centre = Centre.objects.create(
            nom='Centre de Tunis', ville='Tunis', adresse='Adresse test')
        self.donneur = Donneur.objects.create(
            utilisateur=self.user,
            candidature=self._candidature('12345678', 'Leila'))
        self.autre_donneur = Donneur.objects.create(
            utilisateur=self.other_user,
            candidature=self._candidature('87654321', 'Sami'))
        self.user.donneur.mot_de_passe_temporaire = False
        self.user.donneur.save(update_fields=['mot_de_passe_temporaire'])
        self.rendez_vous = RendezVous.objects.create(
            donneur=self.donneur,
            centre=self.centre,
            date_heure=timezone.now() + timedelta(days=3))
        self.autre_rendez_vous = RendezVous.objects.create(
            donneur=self.autre_donneur,
            centre=self.centre,
            date_heure=timezone.now() + timedelta(days=4))
        self.client.login(username='donneur1', password='Test-password-123')

    def _candidature(self, cin, prenom):
        return Candidature.objects.create(
            nom='Test', prenom=prenom, date_naissance='1990-01-01',
            sexe='Homme', cin=cin, telephone='22123456',
            email=f'{cin}@example.tn', ville='Tunis', poids=70,
            consentement=True,
        )

    def test_donneur_ne_peut_pas_demander_le_rendez_vous_d_un_autre(self):
        reponse = self.client.get(
            reverse('donneur_demande', args=[self.autre_rendez_vous.pk]))

        self.assertEqual(reponse.status_code, 404)

    def test_donneur_peut_envoyer_une_demande_pour_son_rendez_vous(self):
        date_souhaitee = date.today() + timedelta(days=7)
        reponse = self.client.post(
            reverse('donneur_demande', args=[self.rendez_vous.pk]),
            {'nouvelle_date': date_souhaitee.isoformat(),
             'motif': 'Je suis indisponible ce jour-là.'},
        )

        self.assertRedirects(reponse, reverse('donneur_rdv'))
        demande = DemandeModification.objects.get(rendez_vous=self.rendez_vous)
        self.assertEqual(demande.nouvelle_date, date_souhaitee)
        self.assertEqual(demande.statut, DemandeModification.Statut.EN_ATTENTE)


class EspaceDonneurTests(TestCase):
    """Menu vertical, accueil (besoins en sang), profil et rendez-vous."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='donneur1', password='Test-password-123')
        self.candidature = Candidature.objects.create(
            nom='Soltani', prenom='Maha', date_naissance='2000-03-05', sexe='Femme',
            cin='12345678', telephone='22308615', email='maha@example.tn',
            ville='Tunis', poids=60, groupe_sanguin='O+', consentement=True)
        self.donneur = Donneur.objects.create(
            utilisateur=self.user, candidature=self.candidature,
            mot_de_passe_temporaire=False)
        self.centre = Centre.objects.create(
            nom='Centre de Tunis', ville='Tunis', adresse='95 rue Test')
        self.client.login(username='donneur1', password='Test-password-123')

    def besoin(self, titre, **champs):
        champs.setdefault('message', 'Message de test pour ce besoin en sang.')
        return BesoinSang.objects.create(centre=self.centre, titre=titre, **champs)

    def test_le_menu_vertical_propose_les_trois_pages(self):
        reponse = self.client.get(reverse('donneur_accueil'))
        self.assertContains(reponse, 'donneur-menu')
        for libelle in ('Accueil', 'Mon profil', 'Mes RDVs'):
            self.assertContains(reponse, libelle)
        for nom in ('donneur_accueil', 'donneur_profil', 'donneur_rdv'):
            self.assertContains(reponse, f'href="{reverse(nom)}"')

    def test_la_page_courante_est_marquee_active(self):
        for nom, attendu in (('donneur_accueil', 'accueil'), ('donneur_profil', 'profil'),
                             ('donneur_rdv', 'rdv')):
            reponse = self.client.get(reverse(nom))
            self.assertEqual(reponse.context['page'], attendu)
            self.assertContains(reponse, 'aria-current="page"', count=1)

    def test_l_accueil_affiche_les_besoins_en_cours(self):
        self.besoin('Besoin ouvert')
        reponse = self.client.get(reverse('donneur_accueil'))
        self.assertContains(reponse, 'Besoin ouvert')
        self.assertContains(reponse, 'Centre de Tunis')

    def test_l_accueil_masque_clotures_expires_et_centres_inactifs(self):
        self.besoin('Besoin cloture', actif=False)
        self.besoin('Besoin expire', date_limite=timezone.localdate() - timedelta(days=1))
        inactif = Centre.objects.create(nom='Centre ferme', ville='Sfax', adresse='x', actif=False)
        BesoinSang.objects.create(centre=inactif, titre='Besoin centre ferme',
                                  message='Message de test pour ce besoin.')
        self.besoin('Besoin valable', date_limite=timezone.localdate())
        reponse = self.client.get(reverse('donneur_accueil'))
        self.assertContains(reponse, 'Besoin valable')
        for titre in ('Besoin cloture', 'Besoin expire', 'Besoin centre ferme'):
            self.assertNotContains(reponse, titre)

    def test_les_besoins_critiques_passent_en_premier(self):
        self.besoin('Normal', urgence='normale')
        self.besoin('Critique', urgence='critique')
        self.besoin('Urgent', urgence='urgente')
        titres = [b.titre for b in self.client.get(reverse('donneur_accueil')).context['besoins']]
        self.assertEqual(titres, ['Critique', 'Urgent', 'Normal'])

    def test_le_donneur_ne_voit_que_son_groupe_et_les_publications_pour_tous(self):
        self.besoin('Pour O+', groupe_sanguin='O+')
        self.besoin('Pour tous')
        self.besoin('Pour AB-', groupe_sanguin='AB-')
        self.besoin('Pour A+', groupe_sanguin='A+')
        reponse = self.client.get(reverse('donneur_accueil'))
        concernes = {b.titre: b.est_concerne for b in reponse.context['besoins']}
        self.assertEqual(concernes, {'Pour O+': True, 'Pour tous': True})
        self.assertNotContains(reponse, 'Pour AB-')
        self.assertNotContains(reponse, 'Pour A+')
        self.assertContains(reponse, 'Votre groupe est concerné')

    def test_sans_groupe_renseigne_le_donneur_voit_toutes_les_publications(self):
        self.candidature.groupe_sanguin = ''
        self.candidature.save()
        self.besoin('Pour O+', groupe_sanguin='O+')
        self.besoin('Pour AB-', groupe_sanguin='AB-')
        self.besoin('Pour tous')
        reponse = self.client.get(reverse('donneur_accueil'))
        self.assertEqual({b.titre for b in reponse.context['besoins']},
                         {'Pour O+', 'Pour AB-', 'Pour tous'})
        self.assertNotContains(reponse, 'Votre groupe est concerné')
        self.assertContains(reponse, 'n’est pas renseigné')

    def test_la_pagination_conserve_le_filtre_par_groupe(self):
        for i in range(7):
            self.besoin(f'Pour O+ numero {i}', groupe_sanguin='O+')
        self.besoin('Pour AB-', groupe_sanguin='AB-')
        deuxieme = self.client.get(reverse('donneur_accueil'), {'page': 2})
        self.assertEqual(len(deuxieme.context['besoins']), 1)
        self.assertNotContains(deuxieme, 'Pour AB-')

    def test_pagination_des_besoins(self):
        for i in range(8):
            self.besoin(f'Besoin numero {i}')
        premiere = self.client.get(reverse('donneur_accueil'))
        self.assertEqual(len(premiere.context['besoins']), 6)
        self.assertContains(premiere, 'Plus anciennes')
        seconde = self.client.get(reverse('donneur_accueil'), {'page': 2})
        self.assertEqual(len(seconde.context['besoins']), 2)

    def test_le_profil_affiche_les_informations(self):
        reponse = self.client.get(reverse('donneur_profil'))
        for texte in ('Maha Soltani', '05/03/2000', 'O+', 'Tunis', '22308615', 'maha@example.tn'):
            self.assertContains(reponse, texte)

    def test_les_rendez_vous_ont_leur_propre_page(self):
        RendezVous.objects.create(
            donneur=self.donneur, centre=self.centre,
            date_heure=timezone.now() + timedelta(days=5))
        RendezVous.objects.create(
            donneur=self.donneur, centre=self.centre,
            date_heure=timezone.now() - timedelta(days=5),
            statut=RendezVous.Statut.EFFECTUE)
        rdv = self.client.get(reverse('donneur_rdv'))
        self.assertContains(rdv, 'Historique')
        self.assertContains(rdv, 'Modifier')
        # Le badge du menu compte les rendez-vous à venir
        self.assertEqual(rdv.context['nb_a_venir'], 1)
        # L'accueil ne mélange plus les rendez-vous
        self.assertNotContains(self.client.get(reverse('donneur_accueil')), 'Historique')

    def test_les_pages_sont_reservees_aux_donneurs(self):
        self.client.logout()
        for nom in ('donneur_accueil', 'donneur_profil', 'donneur_rdv'):
            self.assertEqual(self.client.get(reverse(nom)).status_code, 302)
        autre = get_user_model().objects.create_user('simple', password='Test-password-123')
        self.client.force_login(autre)
        for nom in ('donneur_accueil', 'donneur_profil', 'donneur_rdv'):
            self.assertEqual(self.client.get(reverse(nom)).status_code, 403)