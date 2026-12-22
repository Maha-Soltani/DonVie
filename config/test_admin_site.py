from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from candidatures.models import Candidature
from centres.models import Centre
from donneurs.models import DemandeProfil, RendezVous
from donneurs.test_dons import MOT_DE_PASSE, creer_donneur


class AdminSiteTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('admin', 'a@example.tn', MOT_DE_PASSE)

    # ----- connexion -----
    def test_la_connexion_de_l_admin_passe_par_la_page_de_connexion_donvie(self):
        reponse = self.client.get(reverse('admin:login'), {'next': '/admin/candidatures/'})
        self.assertEqual(reponse.status_code, 302)
        self.assertTrue(reponse['Location'].startswith('/connexion/?profil=admin'))
        self.assertIn('next=/admin/candidatures/', reponse['Location'])

    def test_un_visiteur_est_renvoye_vers_la_connexion_administrateur(self):
        reponse = self.client.get(reverse('admin:index'), follow=True)
        derniere = reponse.redirect_chain[-1][0]
        self.assertTrue(derniere.startswith('/connexion/?profil=admin'), derniere)
        self.assertContains(reponse, 'Connexion administrateur')

    def test_un_administrateur_deja_connecte_va_directement_au_tableau_de_bord(self):
        self.client.force_login(self.admin)
        reponse = self.client.get(reverse('admin:login'))
        self.assertRedirects(reponse, reverse('admin:index'), fetch_redirect_response=False)

    def test_apres_la_connexion_l_administrateur_arrive_sur_l_administration(self):
        reponse = self.client.post(reverse('connexion'), {
            'username': 'admin', 'password': MOT_DE_PASSE, 'profil': 'admin'})
        self.assertRedirects(reponse, reverse('admin:index'), fetch_redirect_response=False)

    def test_un_donneur_n_entre_pas_dans_l_administration(self):
        user, _ = creer_donneur('12345678')
        self.client.force_login(user)
        reponse = self.client.get(reverse('admin:index'), follow=True)
        self.assertTrue(reponse.redirect_chain[-1][0].startswith('/connexion/'))

    # ----- tableau de bord -----
    def test_l_en_tete_et_le_style_donvie(self):
        self.client.force_login(self.admin)
        page = self.client.get(reverse('admin:index'))
        self.assertContains(page, 'Administration')
        self.assertContains(page, 'css/admin-donvie.css')
        self.assertContains(page, 'donvie-logo')
        self.assertContains(page, 'Voir le site')
        self.assertEqual(page.context['site_header'], 'DonVie – Administration')

    def test_le_tableau_de_bord_affiche_les_elements_a_traiter(self):
        self.client.force_login(self.admin)
        user, donneur = creer_donneur('12345678')
        creer_donneur('87654321')
        Candidature.objects.create(
            nom='Nouveau', prenom='Candidat', date_naissance='1990-01-01', sexe='Homme',
            cin='55555555', telephone='22308615', email='n@example.tn', ville='Sfax', poids=70,
            consentement=True)
        DemandeProfil.objects.create(
            donneur=donneur, motif='Changement', changements={'ville': {'avant': 'Tunis', 'apres': 'Sfax'}})
        page = self.client.get(reverse('admin:index'))
        self.assertEqual(page.context['a_traiter'], {'candidatures': 1, 'profils': 1})
        self.assertContains(page, f"{reverse('admin:candidatures_candidature_changelist')}?statut=en_attente")
        self.assertContains(page, f"{reverse('admin:donneurs_demandeprofil_changelist')}?statut__exact=en_attente")
        self.assertContains(page, 'candidature en attente')
        self.assertContains(page, 'modification de profil à examiner')

    def test_le_tableau_de_bord_contient_les_statistiques_et_les_graphiques(self):
        self.client.force_login(self.admin)
        _, donneur = creer_donneur('12345678')
        centre = Centre.objects.create(nom='Centre de Tunis', ville='Tunis', adresse='A')
        RendezVous.objects.create(donneur=donneur, centre=centre, statut=RendezVous.Statut.EFFECTUE,
                                  date_heure=timezone.now() - timedelta(days=5))
        page = self.client.get(reverse('admin:index'))
        for texte in ('Chiffres clés', 'Donneurs inscrits', 'Dons effectués', 'Taux d’acceptation',
                      'Candidatures par statut', 'Donneurs par groupe sanguin',
                      'Rendez-vous par centre', 'Centre de Tunis – Tunis', 'donnees-graphiques'):
            self.assertContains(page, texte)
        self.assertEqual(page.context['kpi']['nb_donneurs'], 1)
        self.assertEqual(page.context['kpi']['dons_effectues'], 1)

    def test_ordre_des_applications_et_des_modeles(self):
        self.client.force_login(self.admin)
        applications = self.client.get(reverse('admin:index')).context['app_list']
        self.assertEqual([a['app_label'] for a in applications], ['candidatures', 'donneurs', 'centres', 'auth'])
        donneurs = [m['object_name'] for m in applications[1]['models']]
        self.assertEqual(donneurs[:3], ['DemandeProfil', 'Donneur', 'RendezVous'])

    def test_les_pages_d_admin_chargent_le_theme_donvie(self):
        self.client.force_login(self.admin)
        for nom in ('admin:candidatures_candidature_changelist', 'admin:donneurs_donneur_changelist',
                    'admin:centres_centre_changelist', 'admin:auth_user_changelist'):
            page = self.client.get(reverse(nom))
            self.assertEqual(page.status_code, 200, nom)
            self.assertContains(page, 'css/admin-donvie.css')

    def test_l_ancien_espace_admin_n_existe_plus(self):
        self.client.force_login(self.admin)
        for adresse in ('/gestion/', '/gestion/stats/', '/gestion/demandes-profil/'):
            self.assertEqual(self.client.get(adresse).status_code, 404, adresse)

    # ----- mise en page -----
    def test_pluriel_francais_des_elements_a_traiter(self):
        self.client.force_login(self.admin)
        page = self.client.get(reverse('admin:index'))          # aucun élément en attente
        self.assertContains(page, 'candidature en attente')
        self.assertNotContains(page, 'candidatures en attente')
        self.assertContains(page, 'modification de profil à examiner')
        self.assertNotContains(page, 'modifications de profil')

    def test_le_tableau_de_bord_n_est_plus_limite_a_600_px(self):
        from pathlib import Path
        css = (Path(__file__).resolve().parent.parent / 'static/css/admin-donvie.css').read_text(encoding='utf-8')
        self.assertEqual(css.count('{'), css.count('}'))                  # accolades équilibrées
        self.assertIn('.dashboard #content {', css)
        bloc = css.split('.dashboard #content {', 1)[1].split('}', 1)[0]
        self.assertIn('width: auto;', bloc)
        self.assertIn('display: grid;', bloc)
        self.assertIn('.dashboard #content > #content-related {', css)
        # La page charge la version récente de la feuille de style
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('admin:index')), 'css/admin-donvie.css?v=3')

    def test_bouton_retourner_en_haut_sur_les_pages_de_l_admin(self):
        self.client.force_login(self.admin)
        for nom in ('admin:index', 'admin:candidatures_candidature_changelist',
                    'admin:donneurs_donneur_changelist', 'admin:auth_user_add'):
            page = self.client.get(reverse(nom))
            self.assertContains(page, 'id="retour-haut"', msg_prefix=nom)
            self.assertContains(page, 'aria-label="Retourner en haut de la page"')
            self.assertContains(page, 'window.scrollTo')
        from pathlib import Path
        css = (Path(__file__).resolve().parent.parent / 'static/css/admin-donvie.css').read_text(encoding='utf-8')
        self.assertIn('button.retour-haut.visible', css)
        self.assertEqual(css.count('{'), css.count('}'))

    def test_le_bouton_n_est_pas_dans_l_espace_donneur(self):
        user, _ = creer_donneur('12345678')
        self.client.force_login(user)
        self.assertNotContains(self.client.get(reverse('donneur_accueil')), 'id="retour-haut"')