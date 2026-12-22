from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from candidatures.models import Candidature
from donneurs.models import DemandeDon, Donneur, RendezVous

from .models import AgentCentre, BesoinSang, Centre

MOT_DE_PASSE = 'Test-password-123'


def creer_donneur(username):
    utilisateur = get_user_model().objects.create_user(username=username, password=MOT_DE_PASSE)
    candidature = Candidature.objects.create(
        nom='Soltani', prenom='Maha', date_naissance='2000-03-05', sexe='Femme', cin=username,
        telephone='22308615', email=f'{username}@example.tn', ville='Tunis', poids=60,
        groupe_sanguin='O+', consentement=True, statut=Candidature.Statut.ACCEPTEE)
    return Donneur.objects.create(
        utilisateur=utilisateur, candidature=candidature, mot_de_passe_temporaire=False)


class DemandesDonCentreTests(TestCase):
    def setUp(self):
        agent = get_user_model().objects.create_user(username='agent1', password=MOT_DE_PASSE)
        self.centre = Centre.objects.create(nom='Centre de Tunis', ville='Tunis', adresse='A')
        self.autre_centre = Centre.objects.create(nom='Centre de Sfax', ville='Sfax', adresse='B')
        AgentCentre.objects.create(utilisateur=agent, centre=self.centre)
        self.donneur = creer_donneur('12345678')
        self.besoin = BesoinSang.objects.create(
            centre=self.centre, titre='Besoin de O+', groupe_sanguin='O+',
            message='Message de test pour ce besoin.')
        self.demain = timezone.localdate() + timedelta(days=1)
        self.demande = DemandeDon.objects.create(
            donneur=self.donneur, centre=self.centre, besoin=self.besoin,
            date_souhaitee=self.demain)
        self.client.login(username='agent1', password=MOT_DE_PASSE)
        self.url = reverse('centre_demande_don', args=[self.demande.pk])
        self.date_rdv = (timezone.now() + timedelta(days=3)).strftime('%Y-%m-%dT%H:%M')

    def test_la_liste_ne_montre_que_les_demandes_du_centre(self):
        autre = creer_donneur('87654321')
        DemandeDon.objects.create(donneur=autre, centre=self.autre_centre,
                                  date_souhaitee=self.demain)
        reponse = self.client.get(reverse('centre_demandes_don'))
        self.assertContains(reponse, 'Maha Soltani', count=1)
        self.assertEqual(len(reponse.context['en_attente']), 1)

    def test_le_tableau_de_bord_compte_les_demandes_de_don(self):
        reponse = self.client.get(reverse('centre_tableau'))
        self.assertEqual(reponse.context['nb_demandes_don'], 1)
        self.assertContains(reponse, 'Demandes de don')

    def test_accepter_cree_le_rendez_vous(self):
        reponse = self.client.post(self.url, {
            'action': 'accepter', 'date_heure': self.date_rdv, 'reponse': 'À bientôt'})
        self.assertRedirects(reponse, reverse('centre_demandes_don'))
        self.demande.refresh_from_db()
        self.assertEqual(self.demande.statut, DemandeDon.Statut.ACCEPTEE)
        self.assertEqual(self.demande.reponse, 'À bientôt')
        rdv = RendezVous.objects.get()
        self.assertEqual(self.demande.rendez_vous, rdv)
        self.assertEqual((rdv.donneur, rdv.centre, rdv.statut),
                         (self.donneur, self.centre, RendezVous.Statut.PLANIFIE))

    def test_accepter_avec_une_date_passee_est_refuse(self):
        passe = (timezone.now() - timedelta(days=1)).strftime('%Y-%m-%dT%H:%M')
        reponse = self.client.post(self.url, {'action': 'accepter', 'date_heure': passe})
        self.assertEqual(reponse.status_code, 200)
        self.demande.refresh_from_db()
        self.assertEqual(self.demande.statut, DemandeDon.Statut.EN_ATTENTE)
        self.assertFalse(RendezVous.objects.exists())

    def test_accepter_est_refuse_si_le_donneur_a_deja_un_rendez_vous(self):
        RendezVous.objects.create(donneur=self.donneur, centre=self.autre_centre,
                                  date_heure=timezone.now() + timedelta(days=9))
        reponse = self.client.post(self.url, {'action': 'accepter', 'date_heure': self.date_rdv})
        self.assertContains(reponse, 'déjà un rendez-vous planifié')
        self.demande.refresh_from_db()
        self.assertEqual(self.demande.statut, DemandeDon.Statut.EN_ATTENTE)
        self.assertEqual(RendezVous.objects.count(), 1)

    def test_refuser_exige_une_raison(self):
        self.assertEqual(self.client.post(self.url, {'action': 'refuser', 'reponse': ''}).status_code, 200)
        self.demande.refresh_from_db()
        self.assertEqual(self.demande.statut, DemandeDon.Statut.EN_ATTENTE)
        self.client.post(self.url, {'action': 'refuser', 'reponse': 'Stock complet pour cette date'})
        self.demande.refresh_from_db()
        self.assertEqual(self.demande.statut, DemandeDon.Statut.REFUSEE)
        self.assertEqual(self.demande.reponse, 'Stock complet pour cette date')
        self.assertFalse(RendezVous.objects.exists())

    def test_demande_deja_traitee(self):
        self.demande.statut = DemandeDon.Statut.REFUSEE
        self.demande.save()
        self.assertRedirects(self.client.get(self.url), reverse('centre_demandes_don'))
        self.client.post(self.url, {'action': 'accepter', 'date_heure': self.date_rdv})
        self.assertFalse(RendezVous.objects.exists())

    def test_impossible_de_traiter_la_demande_d_un_autre_centre(self):
        autre = creer_donneur('87654321')
        demande = DemandeDon.objects.create(donneur=autre, centre=self.autre_centre,
                                            date_souhaitee=self.demain)
        url = reverse('centre_demande_don', args=[demande.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {'action': 'accepter', 'date_heure': self.date_rdv}).status_code, 404)
        demande.refresh_from_db()
        self.assertEqual(demande.statut, DemandeDon.Statut.EN_ATTENTE)

    def test_pages_reservees_aux_agents(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('centre_demandes_don')).status_code, 302)
        simple = get_user_model().objects.create_user('simple', password=MOT_DE_PASSE)
        self.client.force_login(simple)
        self.assertEqual(self.client.get(reverse('centre_demandes_don')).status_code, 403)
        self.assertEqual(self.client.get(self.url).status_code, 403)


class MenuCentreTests(TestCase):
    """La page courante est marquée « active » (en rouge) dans la barre de l'espace centre."""

    def setUp(self):
        agent = get_user_model().objects.create_user(username='agent1', password=MOT_DE_PASSE)
        self.centre = Centre.objects.create(nom='Centre de Tunis', ville='Tunis', adresse='A')
        AgentCentre.objects.create(utilisateur=agent, centre=self.centre)
        self.client.login(username='agent1', password=MOT_DE_PASSE)

    def lien_actif(self, url):
        import re
        contenu = self.client.get(url).content.decode()
        actifs = re.findall(r'<a class="btn btn-outline-primary btn-sm active"\s+href="([^"]+)"', contenu)
        self.assertEqual(len(actifs), 1, url)
        self.assertIn('aria-current="page"', contenu)
        return actifs[0]

    def test_chaque_page_marque_son_bouton(self):
        self.assertEqual(self.lien_actif(reverse('centre_tableau')), reverse('centre_tableau'))
        self.assertEqual(self.lien_actif(reverse('centre_rdv')), reverse('centre_rdv'))
        self.assertEqual(self.lien_actif(reverse('centre_besoins')), reverse('centre_besoins'))
        self.assertEqual(self.lien_actif(reverse('centre_demandes_don')), reverse('centre_demandes_don'))

    def test_les_sous_pages_marquent_leur_section(self):
        self.assertEqual(self.lien_actif(reverse('centre_rdv_nouveau')), reverse('centre_rdv'))
        self.assertEqual(self.lien_actif(reverse('centre_besoin_nouveau')), reverse('centre_besoins'))
        donneur = creer_donneur('12345678')
        demande = DemandeDon.objects.create(
            donneur=donneur, centre=self.centre,
            date_souhaitee=timezone.localdate() + timedelta(days=2))
        self.assertEqual(self.lien_actif(reverse('centre_demande_don', args=[demande.pk])),
                         reverse('centre_demandes_don'))