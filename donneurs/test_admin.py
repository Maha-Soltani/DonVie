from datetime import timedelta
from unittest import mock

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from candidatures.models import Candidature
from centres.models import Centre

from .models import DemandeDon, DemandeProfil, Donneur, RendezVous
from .test_dons import MOT_DE_PASSE, creer_donneur


class AdminDonneursBase(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('admin', 'a@example.tn', MOT_DE_PASSE)
        self.client.force_login(self.admin)
        self.user, self.donneur = creer_donneur('12345678', groupe='')
        self.candidature = self.donneur.candidature


class DemandesProfilAdminTests(AdminDonneursBase):
    def setUp(self):
        super().setUp()
        self.user.email = 'ancien@example.tn'
        self.user.save()
        self.demande = DemandeProfil.objects.create(
            donneur=self.donneur, motif='Changement de coordonnées',
            changements={
                'telephone': {'avant': '22308615', 'apres': '99887766'},
                'email': {'avant': '12345678@example.tn', 'apres': 'nouveau@example.tn'},
                'groupe_sanguin': {'avant': '', 'apres': 'O+'},
                'date_naissance': {'avant': '2000-03-05', 'apres': '2000-03-06'},
            })
        self.url = reverse('admin:donneurs_demandeprofil_change', args=[self.demande.pk])

    def decision(self, bouton, reponse=''):
        return self.client.post(self.url, {bouton: '1', 'reponse': reponse}, follow=True)

    def test_la_liste_montre_les_champs_concernes(self):
        page = self.client.get(reverse('admin:donneurs_demandeprofil_changelist'))
        self.assertContains(page, 'Maha')
        for libelle in ('Téléphone', 'Email', 'Groupe sanguin', 'Date de naissance'):
            self.assertContains(page, libelle)
        self.assertContains(page, 'badge-en_attente')

    def test_la_fiche_affiche_le_tableau_avant_apres_et_le_motif(self):
        page = self.client.get(self.url)
        for texte in ('99887766', 'nouveau@example.tn', 'O+', 'Non renseigné', '06/03/2000',
                      'Changement de coordonnées', 'tableau-changements'):
            self.assertContains(page, texte)
        self.assertContains(page, 'name="_accepter"')
        self.assertContains(page, 'name="_refuser"')
        self.assertNotContains(page, 'name="_save"')
        self.assertContains(page, 'name="reponse"')

    def test_accepter_applique_les_changements_au_profil_et_au_compte(self):
        page = self.decision('_accepter', 'Validé')
        self.assertContains(page, 'ont été appliquées')
        self.candidature.refresh_from_db()
        self.assertEqual(self.candidature.telephone, '99887766')
        self.assertEqual(self.candidature.email, 'nouveau@example.tn')
        self.assertEqual(self.candidature.groupe_sanguin, 'O+')
        self.assertEqual(str(self.candidature.date_naissance), '2000-03-06')
        self.assertEqual(self.candidature.ville, 'Tunis')               # non concerné : inchangé
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'nouveau@example.tn')
        self.demande.refresh_from_db()
        self.assertEqual(self.demande.statut, DemandeProfil.Statut.ACCEPTEE)
        self.assertEqual(self.demande.reponse, 'Validé')
        self.assertIsNotNone(self.demande.date_reponse)
        self.assertTrue(LogEntry.objects.filter(
            object_id=str(self.demande.pk), change_message__contains='appliquées').exists())

    def test_changements_invalides_ne_modifient_rien(self):
        self.demande.changements = {'telephone': {'avant': '22308615', 'apres': 'abc'}}
        self.demande.save()
        page = self.decision('_accepter')
        self.assertContains(page, 'Impossible d’appliquer')
        self.candidature.refresh_from_db()
        self.assertEqual(self.candidature.telephone, '22308615')
        self.demande.refresh_from_db()
        self.assertEqual(self.demande.statut, DemandeProfil.Statut.EN_ATTENTE)

    def test_refuser_exige_une_raison_et_ne_change_rien(self):
        page = self.decision('_refuser', '')
        self.assertContains(page, 'raison du refus')
        self.demande.refresh_from_db()
        self.assertEqual(self.demande.statut, DemandeProfil.Statut.EN_ATTENTE)

        self.decision('_refuser', 'Justificatif manquant')
        self.demande.refresh_from_db()
        self.assertEqual(self.demande.statut, DemandeProfil.Statut.REFUSEE)
        self.assertEqual(self.demande.reponse, 'Justificatif manquant')
        self.candidature.refresh_from_db()
        self.assertEqual(self.candidature.telephone, '22308615')

    def test_demande_deja_traitee_en_lecture_seule(self):
        self.decision('_refuser', 'Raison valable')
        page = self.client.get(self.url)
        self.assertNotContains(page, 'name="_accepter"')
        self.assertNotContains(page, 'name="reponse"')
        self.assertContains(page, 'Raison valable')
        # Une seconde décision n'a aucun effet
        reponse = self.decision('_accepter')
        self.candidature.refresh_from_db()
        self.assertEqual(self.candidature.telephone, '22308615')

    def test_pas_d_ajout_a_la_main(self):
        self.assertEqual(self.client.get(reverse('admin:donneurs_demandeprofil_add')).status_code, 403)


class DonneursAdminTests(AdminDonneursBase):
    def setUp(self):
        super().setUp()
        self.centre = Centre.objects.create(nom='Centre de Tunis', ville='Tunis', adresse='A')

    def test_liste_avec_identifiant_et_nombre_de_dons(self):
        for statut, jours in ((RendezVous.Statut.EFFECTUE, 90), (RendezVous.Statut.EFFECTUE, 200),
                              (RendezVous.Statut.ANNULE, 30)):
            RendezVous.objects.create(donneur=self.donneur, centre=self.centre, statut=statut,
                                      date_heure=timezone.now() - timedelta(days=jours))
        page = self.client.get(reverse('admin:donneurs_donneur_changelist'))
        self.assertContains(page, '12345678')
        donneur = page.context['cl'].result_list[0]
        self.assertEqual(donneur.dons, 2)               # seuls les rendez-vous « effectués » comptent

    def test_recherche_par_cin_et_nom(self):
        creer_donneur('87654321')
        liste = reverse('admin:donneurs_donneur_changelist')
        self.assertEqual(len(self.client.get(liste, {'q': '12345678'}).context['cl'].result_list), 1)
        self.assertEqual(len(self.client.get(liste, {'q': 'soltani'}).context['cl'].result_list), 2)

    def test_la_fiche_est_en_lecture_seule_avec_les_rendez_vous(self):
        RendezVous.objects.create(donneur=self.donneur, centre=self.centre,
                                  date_heure=timezone.now() + timedelta(days=4))
        page = self.client.get(reverse('admin:donneurs_donneur_change', args=[self.donneur.pk]))
        self.assertContains(page, 'Centre de Tunis')
        self.assertContains(page, reverse('admin:candidatures_candidature_change', args=[self.candidature.pk]))
        self.assertNotContains(page, 'name="mot_de_passe_temporaire"')   # aucun champ modifiable

    def test_pas_d_ajout_a_la_main(self):
        self.assertEqual(self.client.get(reverse('admin:donneurs_donneur_add')).status_code, 403)

    def test_action_renvoyer_les_identifiants(self):
        self.candidature.statut = Candidature.Statut.ACCEPTEE
        self.candidature.save()
        self.donneur.mot_de_passe_temporaire = False
        self.donneur.save()
        ancien = self.user.password
        with mock.patch('gestion.services.envoyer_sms_identifiants'):
            self.client.post(reverse('admin:donneurs_donneur_changelist'), {
                'action': 'renvoyer_identifiants', '_selected_action': [self.donneur.pk]}, follow=True)
        self.user.refresh_from_db()
        self.donneur.refresh_from_db()
        self.assertNotEqual(self.user.password, ancien)
        self.assertTrue(self.donneur.mot_de_passe_temporaire)
        self.assertEqual(len(mail.outbox), 1)

    def test_demandes_de_don_et_rendez_vous_sont_consultables(self):
        DemandeDon.objects.create(donneur=self.donneur, centre=self.centre,
                                  date_souhaitee=timezone.localdate() + timedelta(days=3))
        for nom in ('admin:donneurs_demandedon_changelist', 'admin:donneurs_rendezvous_changelist',
                    'admin:donneurs_demandemodification_changelist', 'admin:centres_centre_changelist',
                    'admin:centres_agentcentre_changelist', 'admin:centres_besoinsang_changelist'):
            self.assertEqual(self.client.get(reverse(nom)).status_code, 200, nom)
        self.assertEqual(self.client.get(reverse('admin:donneurs_demandedon_add')).status_code, 403)