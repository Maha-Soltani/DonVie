from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from centres.models import BesoinSang, Centre

from .models import DemandeDon, RendezVous
from .test_dons import MOT_DE_PASSE, creer_donneur


class StatistiquesDonneurTests(TestCase):
    def setUp(self):
        self.user, self.donneur = creer_donneur(sexe='Femme')
        self.centre = Centre.objects.create(nom='Centre de Tunis', ville='Tunis', adresse='A')
        self.client.login(username='12345678', password=MOT_DE_PASSE)
        self.url = reverse('donneur_stats')

    def don(self, jours_avant, statut=RendezVous.Statut.EFFECTUE):
        return RendezVous.objects.create(
            donneur=self.donneur, centre=self.centre, statut=statut,
            date_heure=timezone.now() - timedelta(days=jours_avant))

    def test_le_menu_propose_statistiques_sous_mes_rdvs(self):
        reponse = self.client.get(reverse('donneur_accueil'))
        contenu = reponse.content.decode()
        self.assertContains(reponse, f'href="{self.url}"')
        self.assertLess(contenu.index(reverse('donneur_rdv')), contenu.index(self.url))
        page = self.client.get(self.url)
        self.assertEqual(page.context['page'], 'stats')
        self.assertContains(page, 'aria-current="page"', count=1)

    def test_sans_aucun_don(self):
        page = self.client.get(self.url)
        self.assertEqual(page.context['nb_dons'], 0)
        self.assertTrue(page.context['peut_donner'])
        self.assertIsNone(page.context['prochain_don'])
        self.assertContains(page, 'Vous pouvez donner')

    def test_les_dons_sont_comptes_et_seuls_les_effectues(self):
        self.don(100)
        self.don(200)
        self.don(30, RendezVous.Statut.ANNULE)
        RendezVous.objects.create(donneur=self.donneur, centre=self.centre,
                                  date_heure=timezone.now() + timedelta(days=5))
        page = self.client.get(self.url)
        self.assertEqual(page.context['nb_dons'], 2)
        self.assertEqual(page.context['nb_annules'], 1)
        self.assertEqual(page.context['nb_a_venir_total'], 1)

    def test_delai_avant_le_prochain_don_selon_le_sexe(self):
        self.don(20)                       # dernier don il y a 20 jours
        page = self.client.get(self.url)   # femme : 12 semaines
        self.assertFalse(page.context['peut_donner'])
        dernier = page.context['dernier_don']
        self.assertEqual(page.context['prochain_don'], dernier + timedelta(weeks=12))
        self.assertContains(page, 'Pas encore')

        self.donneur.candidature.sexe = 'Homme'          # homme : 8 semaines
        self.donneur.candidature.save()
        page = self.client.get(self.url)
        self.assertEqual(page.context['prochain_don'], dernier + timedelta(weeks=8))

    def test_apres_le_delai_le_donneur_peut_donner(self):
        self.don(200)
        page = self.client.get(self.url)
        self.assertTrue(page.context['peut_donner'])
        self.assertContains(page, 'délai entre deux dons est respecté')

    def test_le_graphique_des_12_derniers_mois_a_ete_retire(self):
        self.don(10)
        page = self.client.get(self.url)
        self.assertNotContains(page, 'derniers mois')
        self.assertNotContains(page, 'stat-barres')
        self.assertNotIn('mois', page.context)
        self.assertEqual(page.context['nb_dons'], 1)       # les autres statistiques restent

    def test_repartition_des_demandes_de_don(self):
        for statut in ('en_attente', 'acceptee', 'acceptee', 'refusee', 'annulee'):
            DemandeDon.objects.create(donneur=self.donneur, centre=self.centre, statut=statut,
                                      date_souhaitee=timezone.localdate() + timedelta(days=2))
        page = self.client.get(self.url)
        self.assertEqual(page.context['nb_demandes'], 5)
        self.assertEqual(page.context['demandes'], {
            'en_attente': 1, 'acceptee': 2, 'refusee': 1, 'annulee': 1})

    def test_besoins_en_cours_visibles_par_ce_donneur(self):
        message = 'Message de test pour ce besoin.'
        BesoinSang.objects.create(centre=self.centre, titre='O+', groupe_sanguin='O+', message=message)
        BesoinSang.objects.create(centre=self.centre, titre='Tous', message=message)
        BesoinSang.objects.create(centre=self.centre, titre='AB-', groupe_sanguin='AB-', message=message)
        BesoinSang.objects.create(centre=self.centre, titre='Clos', message=message, actif=False)
        page = self.client.get(self.url)
        self.assertEqual(page.context['nb_besoins'], 2)     # O+ et « tous » ; pas AB- ni le clôturé

    def test_groupe_inconnu_compte_toutes_les_publications(self):
        self.donneur.candidature.groupe_sanguin = ''
        self.donneur.candidature.save()
        message = 'Message de test pour ce besoin.'
        BesoinSang.objects.create(centre=self.centre, titre='O+', groupe_sanguin='O+', message=message)
        BesoinSang.objects.create(centre=self.centre, titre='AB-', groupe_sanguin='AB-', message=message)
        page = self.client.get(self.url)
        self.assertEqual(page.context['nb_besoins'], 2)
        self.assertContains(page, 'n’est pas renseigné')

    def test_les_statistiques_sont_personnelles(self):
        _, autre = creer_donneur('87654321')
        RendezVous.objects.create(donneur=autre, centre=self.centre,
                                  statut=RendezVous.Statut.EFFECTUE,
                                  date_heure=timezone.now() - timedelta(days=30))
        self.assertEqual(self.client.get(self.url).context['nb_dons'], 0)

    def test_page_reservee_aux_donneurs(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)