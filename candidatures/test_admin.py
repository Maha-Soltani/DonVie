from io import BytesIO
from pathlib import Path
from unittest import mock

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from donneurs.models import Donneur

from .models import Candidature

MOT_DE_PASSE = 'Test-password-123'


def image_cin(nom):
    contenu = BytesIO()
    Image.new('RGB', (30, 20), 'white').save(contenu, format='PNG')
    return SimpleUploadedFile(nom, contenu.getvalue(), content_type='image/png')


class AdminCandidatureBase(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            'admin', 'admin@example.tn', MOT_DE_PASSE)
        self.client.force_login(self.admin)

    def candidature(self, cin='12345678', statut=Candidature.Statut.EN_ATTENTE, prenom='Maha',
                    nom='Soltani', ville='Tunis', groupe='O+', images=False):
        champs = {}
        if images:
            champs = {'cin_recto': image_cin('recto.png'), 'cin_verso': image_cin('verso.png')}
        c = Candidature.objects.create(
            nom=nom, prenom=prenom, date_naissance='2000-03-05', sexe='Femme', cin=cin,
            telephone='22308615', email=f'{cin}@example.tn', ville=ville, poids=60,
            groupe_sanguin=groupe, consentement=True, statut=statut, **champs)
        if images:
            chemins = [Path(c.cin_recto.path), Path(c.cin_verso.path)]
            self.addCleanup(lambda: [p.unlink(missing_ok=True) for p in chemins])
        return c

    def url_fiche(self, c):
        return reverse('admin:candidatures_candidature_change', args=[c.pk])

    def decision(self, c, bouton, **donnees):
        return self.client.post(self.url_fiche(c), {bouton: '1', 'motif_refus': '', **donnees},
                                follow=True)


class ListeCandidaturesTests(AdminCandidatureBase):
    def test_liste_filtres_par_statut_avec_compteurs(self):
        self.candidature('11111111', prenom='Attente')
        self.candidature('22222222', Candidature.Statut.ACCEPTEE, prenom='Accepte')
        self.candidature('33333333', Candidature.Statut.ACCEPTEE, prenom='Accepte2')
        liste = reverse('admin:candidatures_candidature_changelist')
        page = self.client.get(liste)
        self.assertContains(page, 'Toutes (3)')
        self.assertContains(page, 'En attente (1)')
        self.assertContains(page, 'Acceptées (2)')
        self.assertContains(page, 'Refusées (0)')
        self.assertEqual(len(page.context['cl'].result_list), 3)
        en_attente = self.client.get(liste, {'statut': 'en_attente'})
        self.assertEqual([c.prenom for c in en_attente.context['cl'].result_list], ['Attente'])
        self.assertContains(en_attente, 'badge-en_attente')

    def test_recherche_par_cin_nom_et_email(self):
        self.candidature('11111111', prenom='Leila', nom='Ben Salah')
        self.candidature('22222222', prenom='Sami', nom='Trabelsi')
        liste = reverse('admin:candidatures_candidature_changelist')
        for terme, attendu in (('11111111', 'Leila'), ('trabelsi', 'Sami'), ('22222222@example', 'Sami')):
            resultats = self.client.get(liste, {'q': terme}).context['cl'].result_list
            self.assertEqual([c.prenom for c in resultats], [attendu], terme)

    def test_colonne_compte_donneur(self):
        c = self.candidature('11111111', Candidature.Statut.ACCEPTEE)
        self.candidature('22222222', Candidature.Statut.ACCEPTEE)
        Donneur.objects.create(
            utilisateur=get_user_model().objects.create_user('11111111', password='x'),
            candidature=c)
        page = self.client.get(reverse('admin:candidatures_candidature_changelist'))
        self.assertContains(page, 'icon-yes', count=1)
        self.assertContains(page, 'icon-no', count=1)

    def test_on_ne_peut_pas_ajouter_de_candidature_a_la_main(self):
        self.assertEqual(self.client.get(reverse('admin:candidatures_candidature_add')).status_code, 403)


class FicheEtDecisionTests(AdminCandidatureBase):
    def test_fiche_en_attente_propose_accepter_et_refuser(self):
        c = self.candidature(images=True)
        page = self.client.get(self.url_fiche(c))
        self.assertContains(page, 'name="_accepter"')
        self.assertContains(page, 'name="_refuser"')
        self.assertNotContains(page, 'name="_envoyer"')
        self.assertNotContains(page, 'name="_save"')                  # pas de bouton « Enregistrer »
        self.assertContains(page, 'name="motif_refus"')               # le motif se saisit ici
        for cote in ('recto', 'verso'):
            self.assertContains(page, reverse('admin:candidatures_candidature_cin', args=[c.pk, cote]))

    def test_accepter(self):
        c = self.candidature()
        reponse = self.decision(c, '_accepter')
        self.assertContains(reponse, 'acceptée')
        c.refresh_from_db()
        self.assertEqual(c.statut, Candidature.Statut.ACCEPTEE)
        self.assertIsNotNone(c.date_decision)
        self.assertEqual(c.traitee_par, self.admin)
        self.assertTrue(LogEntry.objects.filter(object_id=str(c.pk), change_message__contains='acceptée').exists())
        # Une décision déjà prise ne peut pas être refaite
        reponse = self.decision(c, '_refuser', motif_refus='Trop tard')
        self.assertContains(reponse, 'déjà été traitée')
        c.refresh_from_db()
        self.assertEqual(c.statut, Candidature.Statut.ACCEPTEE)
        self.assertEqual(c.motif_refus, '')

    def test_refuser_avec_motif(self):
        c = self.candidature()
        reponse = self.decision(c, '_refuser', motif_refus='  Carte CIN illisible  ')
        self.assertContains(reponse, 'refusée')
        c.refresh_from_db()
        self.assertEqual(c.statut, Candidature.Statut.REFUSEE)
        self.assertEqual(c.motif_refus, 'Carte CIN illisible')
        self.assertEqual(c.traitee_par, self.admin)
        # La fiche d'une candidature traitée est en lecture seule
        page = self.client.get(self.url_fiche(c))
        self.assertNotContains(page, 'name="_accepter"')
        self.assertNotContains(page, 'name="motif_refus"')
        self.assertContains(page, 'Carte CIN illisible')

    def test_refuser_sans_motif_est_permis(self):
        c = self.candidature()
        self.decision(c, '_refuser')
        c.refresh_from_db()
        self.assertEqual(c.statut, Candidature.Statut.REFUSEE)

    def test_les_donnees_du_candidat_ne_sont_pas_modifiables(self):
        c = self.candidature()
        self.client.post(self.url_fiche(c), {'nom': 'Pirate', 'ville': 'Nulle part',
                                            'statut': 'acceptee', 'motif_refus': ''})
        c.refresh_from_db()
        self.assertEqual((c.nom, c.ville, c.statut), ('Soltani', 'Tunis', 'en_attente'))

    def test_actions_groupees_accepter_et_creer_les_comptes(self):
        a = self.candidature('11111111')
        b = self.candidature('22222222')
        liste = reverse('admin:candidatures_candidature_changelist')
        self.client.post(liste, {'action': 'accepter_candidatures',
                                 '_selected_action': [a.pk, b.pk]}, follow=True)
        self.assertEqual(Candidature.objects.filter(statut='acceptee').count(), 2)
        with mock.patch('gestion.services.envoyer_sms_identifiants'):
            self.client.post(liste, {'action': 'creer_comptes_donneurs',
                                     '_selected_action': [a.pk, b.pk]}, follow=True)
        self.assertEqual(Donneur.objects.count(), 2)
        self.assertEqual(len(mail.outbox), 2)


class ComptesDonneursTests(AdminCandidatureBase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch('gestion.services.envoyer_sms_identifiants')
        self.sms = patcher.start()
        self.addCleanup(patcher.stop)

    def test_creer_le_compte_envoie_les_identifiants(self):
        c = self.candidature(statut=Candidature.Statut.ACCEPTEE)
        page = self.client.get(self.url_fiche(c))
        self.assertContains(page, 'Créer le compte et envoyer les identifiants')
        self.assertNotContains(page, 'name="_accepter"')

        reponse = self.decision(c, '_envoyer')
        self.assertContains(reponse, 'identifiants envoyés')
        donneur = Donneur.objects.get(candidature=c)
        self.assertEqual(donneur.utilisateur.username, '12345678')            # identifiant = CIN
        self.assertTrue(donneur.mot_de_passe_temporaire)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['12345678@example.tn'])
        self.assertIn('Mot de passe temporaire', mail.outbox[0].body)
        self.sms.assert_called_once()
        # Le mot de passe envoyé permet bien de se connecter
        mdp = [l for l in mail.outbox[0].body.splitlines() if 'Mot de passe temporaire' in l][0].split(': ')[1]
        self.assertTrue(donneur.utilisateur.check_password(mdp))
        self.assertContains(self.client.get(self.url_fiche(c)), 'Renvoyer les identifiants')

    def test_renvoyer_change_le_mot_de_passe_sans_creer_de_second_compte(self):
        c = self.candidature(statut=Candidature.Statut.ACCEPTEE)
        self.decision(c, '_envoyer')
        donneur = Donneur.objects.get(candidature=c)
        donneur.mot_de_passe_temporaire = False
        donneur.save()
        ancien = donneur.utilisateur.password
        self.decision(c, '_envoyer')
        donneur.refresh_from_db()
        self.assertEqual(Donneur.objects.count(), 1)
        self.assertNotEqual(donneur.utilisateur.password, ancien)
        self.assertTrue(donneur.mot_de_passe_temporaire)
        self.assertEqual(len(mail.outbox), 2)

    def test_pas_de_compte_pour_une_candidature_non_acceptee(self):
        c = self.candidature()
        reponse = self.decision(c, '_envoyer')
        self.assertContains(reponse, 'candidature acceptée')
        self.assertFalse(Donneur.objects.exists())
        self.assertEqual(mail.outbox, [])

    def test_si_l_email_echoue_le_compte_existe_quand_meme(self):
        c = self.candidature(statut=Candidature.Statut.ACCEPTEE)
        with mock.patch('gestion.services.envoyer_email_identifiants', side_effect=OSError('serveur absent')):
            reponse = self.decision(c, '_envoyer')
        self.assertContains(reponse, 'l’envoi a échoué')
        self.assertContains(reponse, 'serveur absent')
        self.assertTrue(Donneur.objects.filter(candidature=c).exists())

    def test_cin_deja_utilise_par_un_autre_compte(self):
        get_user_model().objects.create_user('12345678', password='x')
        c = self.candidature(statut=Candidature.Statut.ACCEPTEE)
        reponse = self.decision(c, '_envoyer')
        self.assertContains(reponse, 'existe déjà')
        self.assertFalse(Donneur.objects.exists())


class ImagesCinTests(AdminCandidatureBase):
    def test_l_administrateur_voit_les_images(self):
        c = self.candidature(images=True)
        for cote in ('recto', 'verso'):
            reponse = self.client.get(reverse('admin:candidatures_candidature_cin', args=[c.pk, cote]))
            self.assertEqual(reponse.status_code, 200)
            self.assertEqual(reponse['Content-Type'], 'image/png')
            self.assertIn('no-store', reponse['Cache-Control'])
            self.assertIn('private', reponse['Cache-Control'])
            self.assertTrue(b''.join(reponse.streaming_content).startswith(b'\x89PNG'))

    def test_cote_inconnu_ou_candidature_inconnue(self):
        c = self.candidature(images=True)
        self.assertEqual(self.client.get(reverse('admin:candidatures_candidature_cin', args=[c.pk, 'haut'])).status_code, 404)
        self.assertEqual(self.client.get(reverse('admin:candidatures_candidature_cin', args=[9999, 'recto'])).status_code, 404)

    def test_visiteur_et_simple_utilisateur_n_y_ont_pas_acces(self):
        c = self.candidature(images=True)
        url = reverse('admin:candidatures_candidature_cin', args=[c.pk, 'recto'])
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)
        simple = get_user_model().objects.create_user('simple', password=MOT_DE_PASSE)
        self.client.force_login(simple)
        self.assertEqual(self.client.get(url).status_code, 302)       # renvoyé vers la connexion

    def test_un_staff_sans_permission_n_a_pas_acces(self):
        c = self.candidature(images=True)
        staff = get_user_model().objects.create_user('staff', password=MOT_DE_PASSE, is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(
            reverse('admin:candidatures_candidature_cin', args=[c.pk, 'recto'])).status_code, 403)


class SuppressionTests(AdminCandidatureBase):
    def test_supprimer_efface_la_candidature_et_ses_images(self):
        c = self.candidature(images=True)
        chemins = [Path(c.cin_recto.path), Path(c.cin_verso.path)]
        self.assertTrue(all(p.exists() for p in chemins))
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('admin:candidatures_candidature_delete', args=[c.pk]), {'post': 'yes'})
        self.assertFalse(Candidature.objects.exists())
        self.assertFalse(any(p.exists() for p in chemins))

    def test_une_candidature_avec_compte_est_protegee(self):
        c = self.candidature(images=True, statut=Candidature.Statut.ACCEPTEE)
        Donneur.objects.create(
            utilisateur=get_user_model().objects.create_user('12345678', password='x'), candidature=c)
        chemins = [Path(c.cin_recto.path), Path(c.cin_verso.path)]
        url = reverse('admin:candidatures_candidature_delete', args=[c.pk])
        self.assertContains(self.client.get(url), 'Impossible de supprimer')
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(url, {'post': 'yes'})
        self.assertTrue(Candidature.objects.filter(pk=c.pk).exists())
        self.assertTrue(all(p.exists() for p in chemins))              # images intactes

    def test_suppression_groupee_efface_aussi_les_images(self):
        a, b = self.candidature('11111111', images=True), self.candidature('22222222', images=True)
        chemins = [Path(x.path) for c in (a, b) for x in (c.cin_recto, c.cin_verso)]
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('admin:candidatures_candidature_changelist'), {
                'action': 'delete_selected', '_selected_action': [a.pk, b.pk], 'post': 'yes'})
        self.assertFalse(Candidature.objects.exists())
        self.assertFalse(any(p.exists() for p in chemins))


class PermissionsTests(AdminCandidatureBase):
    def test_un_staff_sans_permission_ne_voit_pas_les_candidatures(self):
        staff = get_user_model().objects.create_user('staff', password=MOT_DE_PASSE, is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(reverse('admin:candidatures_candidature_changelist')).status_code, 403)

    def test_lecture_seule_sans_permission_de_modifier(self):
        c = self.candidature()
        staff = get_user_model().objects.create_user('lecteur', password=MOT_DE_PASSE, is_staff=True)
        staff.user_permissions.add(Permission.objects.get(codename='view_candidature'))
        self.client.force_login(staff)
        page = self.client.get(self.url_fiche(c))
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'name="_accepter"')
        self.assertEqual(self.client.post(self.url_fiche(c), {'_accepter': '1'}).status_code, 403)
        c.refresh_from_db()
        self.assertEqual(c.statut, Candidature.Statut.EN_ATTENTE)

    def test_un_donneur_est_renvoye_vers_la_connexion_administrateur(self):
        donneur = get_user_model().objects.create_user('donneur', password=MOT_DE_PASSE)
        self.client.force_login(donneur)
        reponse = self.client.get(reverse('admin:candidatures_candidature_changelist'), follow=True)
        derniere_etape = reponse.redirect_chain[-1][0]
        self.assertTrue(derniere_etape.startswith('/connexion/?profil=admin'), derniere_etape)
        self.assertIn('next=/admin/candidatures/candidature/', derniere_etape)