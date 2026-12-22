from datetime import date
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from .forms import CandidatureForm
from .models import Candidature


def image_test(nom='cin.png'):
    contenu = BytesIO()
    Image.new('RGB', (20, 20), 'white').save(contenu, format='PNG')
    contenu.seek(0)
    return SimpleUploadedFile(nom, contenu.read(), content_type='image/png')


class CandidatureTests(TestCase):
    def candidature_data(self):
        naissance = date(date.today().year - 25, 1, 1)
        return {
            'nom': 'Ben Salah',
            'prenom': 'Leila',
            'date_naissance': naissance,
            'sexe': 'Femme',
            'cin': '12345678',
            'telephone': '+21622123456',
            'email': 'leila@example.tn',
            'ville': 'Tunis',
            'groupe_sanguin': 'A+',
            'poids': 60,
            'sante': True,
            'consentement': True,
        }

    def test_accueil_enregistre_une_candidature_valide(self):
        reponse = self.client.post(
            reverse('accueil'),
            {**self.candidature_data(),
             'cin_recto': image_test('recto.png'),
             'cin_verso': image_test('verso.png')},
        )

        self.assertRedirects(reponse, reverse('accueil') + '#candidater')
        self.assertEqual(Candidature.objects.count(), 1)

    def test_refuse_age_hors_limites(self):
        donnees = self.candidature_data()
        donnees['date_naissance'] = date(date.today().year - 17, 1, 1)
        form = CandidatureForm(
            donnees,
            {'cin_recto': image_test('recto.png'),
             'cin_verso': image_test('verso.png')},
        )

        self.assertFalse(form.is_valid())
        self.assertIn('date_naissance', form.errors)

    def test_refuse_un_cin_deja_en_attente(self):
        Candidature.objects.create(
            nom='Ben Ali', prenom='Samir', date_naissance='1990-01-01',
            sexe='Homme', cin='12345678', telephone='22123456',
            email='samir@example.tn', ville='Sousse', poids=70,
            consentement=True,
        )
        form = CandidatureForm(
            self.candidature_data(),
            {'cin_recto': image_test('recto.png'),
             'cin_verso': image_test('verso.png')},
        )

        self.assertFalse(form.is_valid())
        self.assertIn('cin', form.errors)


class CentresAccueilTests(TestCase):
    def test_accueil_affiche_les_six_centres(self):
        reponse = self.client.get(reverse('accueil'))
        for nom in ('Centre National de Transfusion Sanguine (CNTS)', 'CRTS Sousse',
                    'CRTS Sfax', 'CRTS Jendouba', 'CRTS Gabès', 'CRTS Gafsa'):
            self.assertContains(reponse, nom)
        self.assertContains(reponse, 'google.com/maps/dir')

    def test_pas_de_carte_ni_de_banques_du_sang(self):
        reponse = self.client.get(reverse('accueil'))
        self.assertNotContains(reponse, 'carte-centres')
        self.assertNotContains(reponse, 'leaflet')
        self.assertNotContains(reponse, 'Banques du sang')


class QuestionsAccueilTests(TestCase):
    def test_le_menu_renvoie_vers_la_faq(self):
        reponse = self.client.get(reverse('accueil'))
        self.assertRegex(reponse.content.decode(), r'href="[^"]*#faq">\s*FAQ\s*</a>')
        self.assertContains(reponse, 'id="faq"')
        self.assertNotContains(reponse, 'Comment ça marche\n                        </a>')

    def test_les_sept_questions_sont_presentes_et_masquees(self):
        reponse = self.client.get(reverse('accueil'))
        self.assertRegex(
            reponse.content.decode(),
            r'accordion-button[^>]*>\s*Comment ça marche \?')
        for question in ('Types de don', 'Qui peut donner son sang ?', 'Que devient votre don ?',
                         'Pourquoi donner son sang ?', 'Comment donner son sang ?',
                         'Où donner son sang ?'):
            self.assertContains(reponse, question)
        # Les réponses sont repliées au départ (aucune n'a la classe « show »)
        self.assertNotContains(reponse, 'accordion-collapse collapse show')
        self.assertContains(reponse, 'accordion-collapse collapse', count=7)

    def test_la_derniere_question_renvoie_vers_les_centres(self):
        reponse = self.client.get(reverse('accueil'))
        self.assertContains(reponse, 'href="#centres"')