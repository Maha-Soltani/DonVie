from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from candidatures.models import Candidature
from centres.models import AgentCentre, Centre
from donneurs.models import Donneur

from .roles import role

MOT_DE_PASSE = 'Test-password-123'


def creer_donneur(username='12345678', temporaire=False):
    """Compte donneur de test (sans images CIN : inutiles ici)."""
    utilisateur = get_user_model().objects.create_user(
        username=username, password=MOT_DE_PASSE)
    candidature = Candidature.objects.create(
        nom='Ben Salah', prenom='Leila', date_naissance='1995-01-01',
        sexe='Femme', cin=username, telephone='22123456', email='l@example.tn',
        ville='Tunis', poids=60, statut=Candidature.Statut.ACCEPTEE)
    donneur = Donneur.objects.create(
        utilisateur=utilisateur, candidature=candidature,
        mot_de_passe_temporaire=temporaire)
    return utilisateur, donneur


class RolesTests(TestCase):
    def test_visiteur_sans_role(self):
        reponse = self.client.get(reverse('centre_tableau'))
        self.assertRedirects(
            reponse, f"{reverse('connexion')}?next={reverse('centre_tableau')}")

    def test_chaque_role_est_reconnu(self):
        admin = get_user_model().objects.create_user('adm', password=MOT_DE_PASSE, is_staff=True)
        donneur, _ = creer_donneur()
        agent = get_user_model().objects.create_user('agent', password=MOT_DE_PASSE)
        centre = Centre.objects.create(nom='Centre', ville='Tunis', adresse='Adresse')
        AgentCentre.objects.create(utilisateur=agent, centre=centre)
        sans_role = get_user_model().objects.create_user('nobody', password=MOT_DE_PASSE)

        self.assertEqual(role(admin), 'admin')
        self.assertEqual(role(donneur), 'donneur')
        self.assertEqual(role(agent), 'centre')
        self.assertIsNone(role(sans_role))

    def test_un_donneur_ne_peut_pas_ouvrir_l_espace_administrateur(self):
        utilisateur, _ = creer_donneur()
        self.client.force_login(utilisateur)
        self.assertEqual(self.client.get(reverse('centre_tableau')).status_code, 403)
        # L'administration renvoie un non-administrateur vers la page de connexion
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 302)

    def test_un_admin_ne_peut_pas_ouvrir_l_espace_donneur(self):
        admin = get_user_model().objects.create_user('adm', password=MOT_DE_PASSE, is_staff=True)
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse('donneur_accueil')).status_code, 403)


class MotDePasseTemporaireTests(TestCase):
    def test_le_donneur_est_oblige_de_changer_son_mot_de_passe(self):
        utilisateur, donneur = creer_donneur(temporaire=True)
        self.client.force_login(utilisateur)

        reponse = self.client.get(reverse('donneur_accueil'))
        self.assertRedirects(reponse, reverse('changer_mot_de_passe'))

        nouveau = 'Nouveau-mdp-456'
        reponse = self.client.post(reverse('changer_mot_de_passe'), {
            'old_password': MOT_DE_PASSE,
            'new_password1': nouveau,
            'new_password2': nouveau,
        })
        self.assertRedirects(reponse, reverse('donneur_accueil'))
        donneur.refresh_from_db()
        self.assertFalse(donneur.mot_de_passe_temporaire)

    def test_le_nouveau_mot_de_passe_doit_etre_different(self):
        utilisateur, donneur = creer_donneur(temporaire=True)
        self.client.force_login(utilisateur)
        self.client.post(reverse('changer_mot_de_passe'), {
            'old_password': MOT_DE_PASSE,
            'new_password1': MOT_DE_PASSE,
            'new_password2': MOT_DE_PASSE,
        })
        donneur.refresh_from_db()
        self.assertTrue(donneur.mot_de_passe_temporaire)

    def test_la_deconnexion_reste_possible(self):
        utilisateur, _ = creer_donneur(temporaire=True)
        self.client.force_login(utilisateur)
        reponse = self.client.post(reverse('deconnexion'))
        self.assertEqual(reponse.status_code, 302)
        self.assertNotIn('_auth_user_id', self.client.session)


class ConnexionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_apres_la_connexion_chaque_role_arrive_chez_lui(self):
        utilisateur, _ = creer_donneur()
        reponse = self.client.post(reverse('connexion'), {
            'username': utilisateur.username, 'password': MOT_DE_PASSE})
        self.assertRedirects(reponse, reverse('donneur_accueil'))

    def test_blocage_apres_cinq_echecs(self):
        utilisateur, _ = creer_donneur()
        for _ in range(5):
            self.client.post(reverse('connexion'), {
                'username': utilisateur.username, 'password': 'mauvais'})

        # Même avec le bon mot de passe, la connexion est refusée pendant le blocage
        reponse = self.client.post(reverse('connexion'), {
            'username': utilisateur.username, 'password': MOT_DE_PASSE})
        self.assertEqual(reponse.status_code, 200)
        self.assertTrue(reponse.context['bloque'])
        self.assertNotIn('_auth_user_id', self.client.session)