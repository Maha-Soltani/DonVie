from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from candidatures.models import Candidature
from centres.models import BesoinSang, Centre

from .models import DemandeDon, DemandeProfil, Donneur, RendezVous

MOT_DE_PASSE = 'Test-password-123'


def creer_donneur(username='12345678', groupe='O+', sexe='Femme', **champs):
    utilisateur = get_user_model().objects.create_user(username=username, password=MOT_DE_PASSE)
    candidature = Candidature.objects.create(
        nom='Soltani', prenom='Maha', date_naissance='2000-03-05', sexe=sexe, cin=username,
        telephone='22308615', email=f'{username}@example.tn', ville='Tunis', poids=60,
        groupe_sanguin=groupe, consentement=True, statut=Candidature.Statut.ACCEPTEE, **champs)
    donneur = Donneur.objects.create(
        utilisateur=utilisateur, candidature=candidature, mot_de_passe_temporaire=False)
    return utilisateur, donneur


class DonnerTests(TestCase):
    def setUp(self):
        self.user, self.donneur = creer_donneur()
        self.centre = Centre.objects.create(nom='Centre de Tunis', ville='Tunis', adresse='95 rue Test')
        self.besoin = BesoinSang.objects.create(
            centre=self.centre, titre='Besoin de O+', groupe_sanguin='O+',
            message='Message de test pour ce besoin.')
        self.client.login(username='12345678', password=MOT_DE_PASSE)
        self.url = reverse('donneur_donner', args=[self.besoin.pk])
        self.demain = timezone.localdate() + timedelta(days=1)

    # ----- le bouton « Donner » -----
    def test_le_bouton_donner_est_a_droite_de_la_publication(self):
        reponse = self.client.get(reverse('donneur_accueil'))
        contenu = reponse.content.decode()
        self.assertContains(reponse, f'href="{self.url}"')
        # Le bouton est dans la colonne de droite, après le contenu de la publication
        self.assertLess(contenu.index('besoin-contenu'), contenu.index('besoin-action'))
        self.assertLess(contenu.index('besoin-action'), contenu.index(f'href="{self.url}"'))
        self.assertLess(contenu.index('Message de test pour ce besoin.'), contenu.index('besoin-action'))

    def test_le_bouton_donner_existe_pour_son_groupe_et_pour_tous_seulement(self):
        autre = BesoinSang.objects.create(centre=self.centre, titre='Besoin de AB-',
                                          groupe_sanguin='AB-', message='Message de test pour AB.')
        tous = BesoinSang.objects.create(centre=self.centre, titre='Besoin pour tous',
                                         message='Message de test pour tous.')
        reponse = self.client.get(reverse('donneur_accueil'))
        self.assertContains(reponse, f'href="{self.url}"')
        self.assertContains(reponse, f'href="{reverse("donneur_donner", args=[tous.pk])}"')
        # Les publications d'un autre groupe ne sont pas affichées du tout
        self.assertNotContains(reponse, 'Besoin de AB-')
        self.assertNotContains(reponse, f'href="{reverse("donneur_donner", args=[autre.pk])}"')

    def test_sans_groupe_connu_le_bouton_donner_est_propose_partout(self):
        self.donneur.candidature.groupe_sanguin = ''
        self.donneur.candidature.save()
        autre = BesoinSang.objects.create(centre=self.centre, titre='Besoin de AB-',
                                          groupe_sanguin='AB-', message='Message de test pour AB.')
        reponse = self.client.get(reverse('donneur_accueil'))
        self.assertContains(reponse, f'href="{self.url}"')
        self.assertContains(reponse, f'href="{reverse("donneur_donner", args=[autre.pk])}"')
        # La page de demande prévient que le centre vérifiera le groupe
        page = self.client.get(self.url)
        self.assertContains(page, 'n’est pas renseigné')
        self.client.post(self.url, {'date_souhaitee': self.demain.isoformat()})
        self.assertEqual(DemandeDon.objects.count(), 1)

    def test_le_bouton_modifier_des_rendez_vous(self):
        rdv = RendezVous.objects.create(donneur=self.donneur, centre=self.centre,
                                        date_heure=timezone.now() + timedelta(days=6))
        passe = RendezVous.objects.create(donneur=self.donneur, centre=self.centre,
                                          statut=RendezVous.Statut.EFFECTUE,
                                          date_heure=timezone.now() - timedelta(days=6))
        page = self.client.get(reverse('donneur_rdv'))
        self.assertContains(page, f'href="{reverse("donneur_demande", args=[rdv.pk])}"')
        self.assertContains(page, 'Modifier')
        self.assertNotContains(page, f'href="{reverse("donneur_demande", args=[passe.pk])}"')

    def test_un_rendez_vous_passe_mais_non_cloture_reste_modifiable(self):
        en_retard = RendezVous.objects.create(
            donneur=self.donneur, centre=self.centre,      # statut « planifié » par défaut
            date_heure=timezone.now() - timedelta(days=11))
        self.assertTrue(en_retard.passe)
        self.assertTrue(en_retard.modifiable)
        page = self.client.get(reverse('donneur_rdv'))
        self.assertContains(page, f'href="{reverse("donneur_demande", args=[en_retard.pk])}"')
        self.assertContains(page, 'n’a pas été clôturé')
        # La demande de modification est acceptée par le serveur
        reponse = self.client.post(reverse('donneur_demande', args=[en_retard.pk]), {
            'nouvelle_date': (timezone.localdate() + timedelta(days=7)).isoformat(),
            'motif': 'Je n’ai pas pu venir'})
        self.assertRedirects(reponse, reverse('donneur_rdv'))
        self.assertEqual(en_retard.demandes.count(), 1)

    def test_les_rendez_vous_effectues_ou_annules_ne_sont_pas_modifiables(self):
        for statut in (RendezVous.Statut.EFFECTUE, RendezVous.Statut.ANNULE):
            rdv = RendezVous.objects.create(
                donneur=self.donneur, centre=self.centre, statut=statut,
                date_heure=timezone.now() + timedelta(days=4))
            self.assertFalse(rdv.modifiable)

    def test_le_bouton_donner_a_une_position_et_une_largeur_fixes(self):
        contenu = self.client.get(reverse('donneur_accueil')).content.decode()
        self.assertIn('besoin-action ms-auto', contenu)
        self.assertIn('flex: 0 0 10.5rem; margin-right: 1rem;', contenu)
        self.assertIn('btn btn-primary w-100', contenu)

    def test_apres_une_demande_de_modification_le_bouton_est_grise(self):
        from .models import DemandeModification
        rdv = RendezVous.objects.create(donneur=self.donneur, centre=self.centre,
                                        date_heure=timezone.now() + timedelta(days=6))
        DemandeModification.objects.create(
            rendez_vous=rdv, nouvelle_date=timezone.localdate() + timedelta(days=9),
            motif='Indisponible ce jour-là')
        page = self.client.get(reverse('donneur_rdv'))
        self.assertContains(page, 'Modification demandée')
        self.assertNotContains(page, f'href="{reverse("donneur_demande", args=[rdv.pk])}"')

    def test_apres_la_demande_le_bouton_devient_demande_envoyee(self):
        DemandeDon.objects.create(donneur=self.donneur, centre=self.centre,
                                  besoin=self.besoin, date_souhaitee=self.demain)
        reponse = self.client.get(reverse('donneur_accueil'))
        self.assertContains(reponse, 'Demande envoyée')
        self.assertNotContains(reponse, f'href="{self.url}"')

    # ----- la demande -----
    def test_demande_valide(self):
        self.assertContains(self.client.get(self.url), 'Besoin de O+')
        reponse = self.client.post(self.url, {'date_souhaitee': self.demain.isoformat()})
        self.assertRedirects(reponse, reverse('donneur_rdv'))
        demande = DemandeDon.objects.get()
        self.assertEqual(demande.donneur, self.donneur)
        self.assertEqual(demande.centre, self.centre)          # le centre qui a publié
        self.assertEqual(demande.besoin, self.besoin)
        self.assertEqual(demande.date_souhaitee, self.demain)
        self.assertEqual(demande.statut, DemandeDon.Statut.EN_ATTENTE)
        self.assertFalse(RendezVous.objects.exists())           # pas de RDV avant l'acceptation

    def test_dates_refusees(self):
        aujourdhui = timezone.localdate()
        for date in (aujourdhui, aujourdhui - timedelta(days=3), aujourdhui + timedelta(days=120)):
            reponse = self.client.post(self.url, {'date_souhaitee': date.isoformat()})
            self.assertEqual(reponse.status_code, 200, date)
        reponse = self.client.post(self.url, {'date_souhaitee': ''})
        self.assertEqual(reponse.status_code, 200)
        self.assertFalse(DemandeDon.objects.exists())

    def test_la_date_limite_de_la_publication_est_respectee(self):
        self.besoin.date_limite = timezone.localdate() + timedelta(days=3)
        self.besoin.save()
        trop_tard = timezone.localdate() + timedelta(days=5)
        self.assertEqual(self.client.post(self.url, {'date_souhaitee': trop_tard.isoformat()}).status_code, 200)
        self.assertFalse(DemandeDon.objects.exists())
        ok = timezone.localdate() + timedelta(days=3)
        self.client.post(self.url, {'date_souhaitee': ok.isoformat()})
        self.assertEqual(DemandeDon.objects.count(), 1)

    def test_publication_d_un_autre_groupe_refusee(self):
        autre = BesoinSang.objects.create(centre=self.centre, titre='AB-', groupe_sanguin='AB-',
                                          message='Message de test pour AB.')
        url = reverse('donneur_donner', args=[autre.pk])
        self.assertRedirects(self.client.get(url), reverse('donneur_accueil'))
        self.client.post(url, {'date_souhaitee': self.demain.isoformat()})
        self.assertFalse(DemandeDon.objects.exists())

    def test_publication_cloturee_expiree_ou_centre_inactif(self):
        self.besoin.actif = False
        self.besoin.save()
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.besoin.actif = True
        self.besoin.date_limite = timezone.localdate() - timedelta(days=1)
        self.besoin.save()
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.besoin.date_limite = None
        self.besoin.save()
        self.centre.actif = False
        self.centre.save()
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_un_rendez_vous_deja_planifie_bloque_la_demande(self):
        RendezVous.objects.create(donneur=self.donneur, centre=self.centre,
                                  date_heure=timezone.now() + timedelta(days=10))
        self.assertRedirects(self.client.get(self.url), reverse('donneur_accueil'))
        self.client.post(self.url, {'date_souhaitee': self.demain.isoformat()})
        self.assertFalse(DemandeDon.objects.exists())

    def test_une_seule_demande_en_attente_a_la_fois(self):
        DemandeDon.objects.create(donneur=self.donneur, centre=self.centre,
                                  besoin=self.besoin, date_souhaitee=self.demain)
        self.assertRedirects(self.client.get(self.url), reverse('donneur_accueil'))
        self.client.post(self.url, {'date_souhaitee': self.demain.isoformat()})
        self.assertEqual(DemandeDon.objects.count(), 1)

    def test_delai_entre_deux_dons_selon_le_sexe(self):
        RendezVous.objects.create(
            donneur=self.donneur, centre=self.centre, statut=RendezVous.Statut.EFFECTUE,
            date_heure=timezone.now() - timedelta(weeks=3))
        # Femme : 12 semaines -> dans 8 semaines c'est trop tôt, dans 10 semaines c'est bon
        tot = timezone.localdate() + timedelta(weeks=8)
        self.assertEqual(self.client.post(self.url, {'date_souhaitee': tot.isoformat()}).status_code, 200)
        self.assertFalse(DemandeDon.objects.exists())
        bon = timezone.localdate() + timedelta(weeks=10)
        self.client.post(self.url, {'date_souhaitee': bon.isoformat()})
        self.assertEqual(DemandeDon.objects.count(), 1)

    def test_delai_plus_court_pour_un_homme(self):
        DemandeDon.objects.all().delete()
        user, homme = creer_donneur('87654321', sexe='Homme')
        RendezVous.objects.create(donneur=homme, centre=self.centre,
                                  statut=RendezVous.Statut.EFFECTUE,
                                  date_heure=timezone.now() - timedelta(weeks=1))
        self.client.login(username='87654321', password=MOT_DE_PASSE)
        date = timezone.localdate() + timedelta(weeks=8)      # 9 semaines après le dernier don
        self.client.post(self.url, {'date_souhaitee': date.isoformat()})
        self.assertEqual(DemandeDon.objects.filter(donneur=homme).count(), 1)

    # ----- annulation et affichage -----
    def test_annuler_sa_demande(self):
        demande = DemandeDon.objects.create(donneur=self.donneur, centre=self.centre,
                                            besoin=self.besoin, date_souhaitee=self.demain)
        url = reverse('donneur_demande_don_annuler', args=[demande.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        demande.refresh_from_db()
        self.assertEqual(demande.statut, DemandeDon.Statut.ANNULEE)
        self.assertEqual(self.client.post(url).status_code, 404)     # plus en attente

    def test_impossible_d_annuler_la_demande_d_un_autre(self):
        _, autre = creer_donneur('11112222')
        demande = DemandeDon.objects.create(donneur=autre, centre=self.centre,
                                            besoin=self.besoin, date_souhaitee=self.demain)
        reponse = self.client.post(reverse('donneur_demande_don_annuler', args=[demande.pk]))
        self.assertEqual(reponse.status_code, 404)
        demande.refresh_from_db()
        self.assertEqual(demande.statut, DemandeDon.Statut.EN_ATTENTE)

    def test_mes_rdvs_affiche_les_demandes_de_don(self):
        DemandeDon.objects.create(donneur=self.donneur, centre=self.centre,
                                  besoin=self.besoin, date_souhaitee=self.demain)
        reponse = self.client.get(reverse('donneur_rdv'))
        self.assertContains(reponse, 'Mes demandes de don')
        self.assertContains(reponse, 'En attente')
        self.assertContains(reponse, 'Centre de Tunis')


class ModifierProfilTests(TestCase):
    def setUp(self):
        self.user, self.donneur = creer_donneur()
        self.client.login(username='12345678', password=MOT_DE_PASSE)
        self.url = reverse('donneur_profil_modifier')
        self.base = {
            'prenom': 'Maha', 'nom': 'Soltani', 'date_naissance': '2000-03-05',
            'groupe_sanguin': 'O+', 'ville': 'Tunis', 'telephone': '22308615',
            'email': '12345678@example.tn', 'motif': 'Le numéro a changé récemment.',
        }

    def test_le_profil_propose_un_bouton_modifier(self):
        reponse = self.client.get(reverse('donneur_profil'))
        self.assertContains(reponse, f'href="{self.url}"')
        self.assertContains(reponse, 'Modifier')

    def test_le_formulaire_est_prerempli(self):
        reponse = self.client.get(self.url)
        for valeur in ('Maha', 'Soltani', '2000-03-05', 'Tunis', '22308615'):
            self.assertContains(reponse, valeur)

    def test_la_demande_ne_garde_que_les_champs_modifies(self):
        donnees = {**self.base, 'telephone': '99887766', 'ville': 'Sfax'}
        reponse = self.client.post(self.url, donnees)
        self.assertRedirects(reponse, reverse('donneur_profil'))
        demande = DemandeProfil.objects.get()
        self.assertEqual(demande.donneur, self.donneur)
        self.assertEqual(demande.statut, DemandeProfil.Statut.EN_ATTENTE)
        self.assertEqual(demande.changements, {
            'telephone': {'avant': '22308615', 'apres': '99887766'},
            'ville': {'avant': 'Tunis', 'apres': 'Sfax'},
        })
        # Le profil n'est PAS modifié tant que l'administrateur n'a pas accepté
        self.donneur.candidature.refresh_from_db()
        self.assertEqual(self.donneur.candidature.ville, 'Tunis')
        self.assertEqual(self.donneur.candidature.telephone, '22308615')

    def test_changement_de_groupe_sanguin_et_de_date(self):
        donnees = {**self.base, 'groupe_sanguin': 'A+', 'date_naissance': '2001-04-06'}
        self.client.post(self.url, donnees)
        demande = DemandeProfil.objects.get()
        self.assertEqual(demande.changements['groupe_sanguin'], {'avant': 'O+', 'apres': 'A+'})
        self.assertEqual(demande.changements['date_naissance'],
                         {'avant': '2000-03-05', 'apres': '2001-04-06'})
        self.assertIn(('Date de naissance', '05/03/2000', '06/04/2001'), demande.lignes)

    def test_demande_invalide(self):
        cas = [
            self.base,                                              # rien n'a changé
            {**self.base, 'ville': 'Sfax', 'motif': ''},            # motif manquant
            {**self.base, 'ville': 'Sfax', 'motif': 'abc'},         # motif trop court
            {**self.base, 'telephone': 'abc'},                      # téléphone invalide
            {**self.base, 'email': 'pas-un-email'},                 # email invalide
            {**self.base, 'groupe_sanguin': 'Z+'},                  # groupe inconnu
            {**self.base, 'date_naissance': '2015-01-01'},          # trop jeune
            {**self.base, 'prenom': ''},                            # champ vide
        ]
        for donnees in cas:
            self.assertEqual(self.client.post(self.url, donnees).status_code, 200, donnees)
        self.assertFalse(DemandeProfil.objects.exists())

    def test_une_seule_demande_en_attente(self):
        self.client.post(self.url, {**self.base, 'ville': 'Sfax'})
        reponse = self.client.get(self.url)
        self.assertRedirects(reponse, reverse('donneur_profil'))
        self.client.post(self.url, {**self.base, 'ville': 'Sousse'})
        self.assertEqual(DemandeProfil.objects.count(), 1)
        profil = self.client.get(reverse('donneur_profil'))
        self.assertContains(profil, 'Demande de modification en attente')
        self.assertNotContains(profil, f'href="{self.url}"')

    def test_le_profil_affiche_la_reponse_de_l_administrateur(self):
        DemandeProfil.objects.create(
            donneur=self.donneur, changements={'ville': {'avant': 'Tunis', 'apres': 'Sfax'}},
            motif='Déménagement', statut=DemandeProfil.Statut.REFUSEE,
            reponse='Justificatif manquant', date_reponse=timezone.now())
        reponse = self.client.get(reverse('donneur_profil'))
        self.assertContains(reponse, 'refusée')
        self.assertContains(reponse, 'Justificatif manquant')
        self.assertContains(reponse, f'href="{self.url}"')       # il peut refaire une demande