from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from candidatures.models import Candidature
from donneurs.models import DemandeModification, Donneur, RendezVous

from .models import AgentCentre, BesoinSang, Centre


class CentreTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.agent = user_model.objects.create_user(
            username='agent1', password='Test-password-123')
        self.centre = Centre.objects.create(
            nom='Centre de Tunis', ville='Tunis', adresse='Adresse Tunis')
        self.autre_centre = Centre.objects.create(
            nom='Centre de Sfax', ville='Sfax', adresse='Adresse Sfax')
        AgentCentre.objects.create(utilisateur=self.agent, centre=self.centre)
        self.donneur = Donneur.objects.create(
            utilisateur=user_model.objects.create_user(
                username='donneur1', password='Test-password-123'),
            candidature=self._candidature('12345678', 'Leila'))
        self.autre_donneur = Donneur.objects.create(
            utilisateur=user_model.objects.create_user(
                username='donneur2', password='Test-password-123'),
            candidature=self._candidature('87654321', 'Sami'))
        self.rendez_vous = RendezVous.objects.create(
            donneur=self.donneur,
            centre=self.centre,
            date_heure=timezone.now() + timedelta(days=3))
        self.autre_rendez_vous = RendezVous.objects.create(
            donneur=self.autre_donneur,
            centre=self.autre_centre,
            date_heure=timezone.now() + timedelta(days=4))
        self.client.login(username='agent1', password='Test-password-123')

    def _candidature(self, cin, prenom):
        return Candidature.objects.create(
            nom='Test', prenom=prenom, date_naissance='1990-01-01',
            sexe='Homme', cin=cin, telephone='22123456',
            email=f'{cin}@example.tn', ville='Tunis', poids=70,
            consentement=True,
        )

    def test_agent_ne_voit_que_les_rendez_vous_de_son_centre(self):
        reponse = self.client.get(reverse('centre_rdv'))

        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(list(reponse.context['rdvs']), [self.rendez_vous])

    def test_agent_ne_peut_pas_modifier_le_rendez_vous_d_un_autre_centre(self):
        reponse = self.client.post(
            reverse('centre_rdv_statut', args=[self.autre_rendez_vous.pk]),
            {'action': 'annule'},
        )

        self.assertEqual(reponse.status_code, 404)
        self.autre_rendez_vous.refresh_from_db()
        self.assertEqual(self.autre_rendez_vous.statut, RendezVous.Statut.PLANIFIE)

    def test_accepter_demande_deplace_le_rendez_vous(self):
        demande = DemandeModification.objects.create(
            rendez_vous=self.rendez_vous,
            nouvelle_date=date.today() + timedelta(days=5),
            motif='Indisponibilité du donneur.',
        )
        nouvelle_date_heure = timezone.now() + timedelta(days=6)

        reponse = self.client.post(
            reverse('centre_demande', args=[demande.pk]),
            {'action': 'accepter',
             'date_heure': timezone.localtime(nouvelle_date_heure).strftime(
                 '%Y-%m-%dT%H:%M'),
             'reponse': 'Nouvelle date confirmée.'},
        )

        self.assertRedirects(reponse, reverse('centre_tableau'))
        demande.refresh_from_db()
        self.rendez_vous.refresh_from_db()
        self.assertEqual(demande.statut, DemandeModification.Statut.ACCEPTEE)
        self.assertEqual(
            timezone.localtime(self.rendez_vous.date_heure).strftime('%Y-%m-%dT%H:%M'),
            timezone.localtime(nouvelle_date_heure).strftime('%Y-%m-%dT%H:%M'),
        )


class BesoinsCentreTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.agent = user_model.objects.create_user(username='agent1', password='Test-password-123')
        self.centre = Centre.objects.create(nom='Centre de Tunis', ville='Tunis', adresse='A')
        self.autre_centre = Centre.objects.create(nom='Centre de Sfax', ville='Sfax', adresse='B')
        AgentCentre.objects.create(utilisateur=self.agent, centre=self.centre)
        self.client.login(username='agent1', password='Test-password-123')
        self.donnees = {
            'titre': 'Besoin urgent de sang O-', 'groupe_sanguin': 'O-',
            'urgence': 'critique', 'message': 'Merci de vous présenter au centre rapidement.',
            'date_limite': (timezone.localdate() + timedelta(days=5)).isoformat(),
        }

    def test_publier_un_besoin_l_attache_au_centre_de_l_agent(self):
        reponse = self.client.post(reverse('centre_besoin_nouveau'), self.donnees)
        self.assertRedirects(reponse, reverse('centre_besoins'))
        besoin = BesoinSang.objects.get()
        self.assertEqual(besoin.centre, self.centre)
        self.assertEqual(besoin.groupe_sanguin, 'O-')
        self.assertTrue(besoin.en_cours)

    def test_le_centre_ne_peut_pas_choisir_un_autre_centre(self):
        self.client.post(reverse('centre_besoin_nouveau'),
                         {**self.donnees, 'centre': self.autre_centre.pk})
        self.assertEqual(BesoinSang.objects.get().centre, self.centre)

    def test_tous_les_groupes_et_sans_date_limite_sont_acceptes(self):
        donnees = {**self.donnees, 'groupe_sanguin': '', 'date_limite': ''}
        self.client.post(reverse('centre_besoin_nouveau'), donnees)
        besoin = BesoinSang.objects.get()
        self.assertEqual(besoin.groupe_sanguin, '')
        self.assertIsNone(besoin.date_limite)

    def test_formulaire_invalide(self):
        for modif in ({'titre': 'ab'}, {'message': 'court'},
                      {'date_limite': (timezone.localdate() - timedelta(days=1)).isoformat()},
                      {'groupe_sanguin': 'Z+'}):
            reponse = self.client.post(reverse('centre_besoin_nouveau'), {**self.donnees, **modif})
            self.assertEqual(reponse.status_code, 200, modif)
        self.assertFalse(BesoinSang.objects.exists())

    def test_la_liste_ne_montre_que_les_publications_du_centre(self):
        BesoinSang.objects.create(centre=self.centre, titre='Le notre', message='Message de test long.')
        BesoinSang.objects.create(centre=self.autre_centre, titre='Celui des autres', message='Message de test long.')
        reponse = self.client.get(reverse('centre_besoins'))
        self.assertContains(reponse, 'Le notre')
        self.assertNotContains(reponse, 'Celui des autres')

    def test_cloturer_et_supprimer(self):
        besoin = BesoinSang.objects.create(centre=self.centre, titre='A cloturer', message='Message de test long.')
        self.assertEqual(self.client.get(reverse('centre_besoin_cloturer', args=[besoin.pk])).status_code, 405)
        self.client.post(reverse('centre_besoin_cloturer', args=[besoin.pk]))
        besoin.refresh_from_db()
        self.assertFalse(besoin.actif)
        self.assertEqual(besoin.statut_libelle, 'Clôturé')
        self.client.post(reverse('centre_besoin_supprimer', args=[besoin.pk]))
        self.assertFalse(BesoinSang.objects.exists())

    def test_impossible_de_toucher_aux_publications_d_un_autre_centre(self):
        besoin = BesoinSang.objects.create(centre=self.autre_centre, titre='Pas a nous', message='Message de test long.')
        self.assertEqual(self.client.post(reverse('centre_besoin_cloturer', args=[besoin.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('centre_besoin_supprimer', args=[besoin.pk])).status_code, 404)
        besoin.refresh_from_db()
        self.assertTrue(besoin.actif)

    def test_statut_expire(self):
        besoin = BesoinSang.objects.create(
            centre=self.centre, titre='Trop tard', message='Message de test long.',
            date_limite=timezone.localdate() - timedelta(days=1))
        self.assertEqual(besoin.statut_libelle, 'Expiré')
        self.assertFalse(besoin.en_cours)

    def test_pages_reservees_aux_agents(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('centre_besoins')).status_code, 302)
        simple = get_user_model().objects.create_user('simple', password='Test-password-123')
        self.client.force_login(simple)
        self.assertEqual(self.client.get(reverse('centre_besoins')).status_code, 403)
        self.assertEqual(self.client.get(reverse('centre_besoin_nouveau')).status_code, 403)