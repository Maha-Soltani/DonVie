from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from centres.models import AgentCentre, Centre
from donneurs.test_dons import MOT_DE_PASSE, creer_donneur


class ConnexionParProfilTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.url = reverse('connexion')
        user_model = get_user_model()
        creer_donneur('12345678')
        centre = Centre.objects.create(nom='Centre de Tunis', ville='Tunis', adresse='A')
        agent = user_model.objects.create_user('agent-tunis', password=MOT_DE_PASSE)
        AgentCentre.objects.create(utilisateur=agent, centre=centre)
        user_model.objects.create_user('admin', password=MOT_DE_PASSE, is_staff=True)

    def connexion(self, identifiant, profil=None):
        donnees = {'username': identifiant, 'password': MOT_DE_PASSE}
        if profil:
            donnees['profil'] = profil
        return self.client.post(self.url, donnees)

    # ----- affichage -----
    def test_deux_boutons_en_haut_donneur_actif_par_defaut(self):
        page = self.client.get(self.url)
        self.assertRegex(page.content.decode(), r'Donneur\s*</a>')
        self.assertRegex(page.content.decode(), r'Centre\s*</a>')
        self.assertEqual(page.context['profil'], 'donneur')
        self.assertContains(page, 'aria-current="page"', count=1)
        self.assertContains(page, 'Connexion donneur')
        self.assertContains(page, 'Identifiant (numéro de CIN)')
        self.assertContains(page, '<input type="hidden" name="profil" value="donneur">', html=True)

    def test_bouton_centre(self):
        page = self.client.get(self.url, {'profil': 'centre'})
        self.assertEqual(page.context['profil'], 'centre')
        self.assertContains(page, 'Connexion centre')
        self.assertContains(page, 'Identifiant du centre')
        self.assertContains(page, '<input type="hidden" name="profil" value="centre">', html=True)

    def test_aucun_lien_acces_administrateur_n_est_affiche(self):
        for adresse in (self.url, f'{self.url}?profil=centre', f'{self.url}?profil=admin'):
            page = self.client.get(adresse)
            self.assertNotContains(page, 'Accès administrateur')
            self.assertNotContains(page, 'profil=admin')

    def test_l_adresse_administrateur_reste_utilisable_sans_lien(self):
        page = self.client.get(self.url, {'profil': 'admin'})
        self.assertContains(page, 'Connexion administrateur')
        self.assertContains(page, 'name="profil" value="admin"')

    def test_pas_de_boutons_donneur_et_centre_en_mode_administrateur(self):
        page = self.client.get(self.url, {'profil': 'admin'})
        self.assertNotContains(page, 'aria-label="Type de compte"')
        self.assertNotContains(page, 'profil=donneur')
        self.assertNotContains(page, 'profil=centre')
        self.assertNotContains(page, 'aria-current="page"')
        # Les boutons restent affichés pour les donneurs et les centres
        for profil in ('donneur', 'centre'):
            autre = self.client.get(self.url, {'profil': profil})
            self.assertContains(autre, 'aria-label="Type de compte"')

    def test_en_mode_administrateur_le_formulaire_reste_complet(self):
        page = self.client.get(self.url, {'profil': 'admin'})
        self.assertContains(page, 'Identifiant')
        self.assertContains(page, 'Se connecter')
        self.assertContains(page, 'Retourner à l’accueil')

    def test_profil_inconnu_ramene_a_donneur(self):
        self.assertEqual(self.client.get(self.url, {'profil': 'pirate'}).context['profil'], 'donneur')

    def test_le_parametre_next_est_conserve_dans_les_boutons(self):
        page = self.client.get(self.url, {'next': '/centre/besoins/'})
        self.assertContains(page, 'href="?profil=centre&amp;next=/centre/besoins/"')

    # ----- connexion selon le bouton -----
    def test_chaque_profil_se_connecte_depuis_son_bouton(self):
        self.assertRedirects(self.connexion('12345678', 'donneur'), reverse('donneur_accueil'),
                             fetch_redirect_response=False)
        self.client.logout()
        self.assertRedirects(self.connexion('agent-tunis', 'centre'), reverse('centre_tableau'),
                             fetch_redirect_response=False)
        self.client.logout()
        self.assertRedirects(self.connexion('admin', 'admin'), reverse('admin:index'),
                             fetch_redirect_response=False)

    def test_un_compte_centre_ne_peut_pas_se_connecter_par_le_bouton_donneur(self):
        reponse = self.connexion('agent-tunis', 'donneur')
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, 'compte centre')
        self.assertContains(reponse, 'Cliquez sur « Centre »')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_un_compte_donneur_ne_peut_pas_se_connecter_par_le_bouton_centre(self):
        reponse = self.connexion('12345678', 'centre')
        self.assertContains(reponse, 'compte donneur')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_un_administrateur_sur_le_mauvais_bouton_est_dirige_vers_son_adresse(self):
        reponse = self.connexion('admin', 'donneur')
        self.assertContains(reponse, 'compte administrateur')
        self.assertContains(reponse, 'profil=admin')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_sans_profil_envoye_la_connexion_reste_possible(self):
        self.assertEqual(self.connexion('agent-tunis').status_code, 302)

    def test_mauvais_mot_de_passe_garde_le_profil_choisi(self):
        reponse = self.client.post(self.url, {
            'username': 'agent-tunis', 'password': 'faux', 'profil': 'centre'})
        self.assertContains(reponse, 'Identifiant ou mot de passe incorrect')
        self.assertEqual(reponse.context['profil'], 'centre')

    def test_se_tromper_de_bouton_ne_compte_pas_comme_un_echec(self):
        for _ in range(6):
            self.connexion('agent-tunis', 'donneur')
        reponse = self.connexion('agent-tunis', 'centre')
        self.assertEqual(reponse.status_code, 302)               # pas bloqué