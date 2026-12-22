import sqlite3
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings

from candidatures.models import Candidature
from centres.models import AgentCentre, Centre
from donneurs.models import DemandeModification, Donneur, RendezVous


TABLES_DONVIE = (
    'django_migrations',
    'auth_user',
    'candidatures_candidature',
    'centres_centre',
    'centres_agentcentre',
    'donneurs_donneur',
    'donneurs_rendezvous',
    'donneurs_demandemodification',
)


def create_database(path, valeur):
    connection = sqlite3.connect(path)
    try:
        for table in TABLES_DONVIE:
            connection.execute(f'CREATE TABLE {table} (id INTEGER PRIMARY KEY)')
        connection.execute('CREATE TABLE marqueur (valeur TEXT)')
        connection.execute('INSERT INTO marqueur VALUES (?)', [valeur])
        connection.commit()
    finally:
        connection.close()


def read_marker(path):
    connection = sqlite3.connect(path)
    try:
        return connection.execute('SELECT valeur FROM marqueur').fetchone()[0]
    finally:
        connection.close()


class DatabaseCommandTests(SimpleTestCase):
    def test_backup_copies_and_validates_database(self):
        with tempfile.TemporaryDirectory() as dossier:
            source = Path(dossier) / 'source.sqlite3'
            backup = Path(dossier) / 'backup.sqlite3'
            create_database(source, 'source')

            with override_settings(DATABASES={
                'default': {
                    'ENGINE': 'django.db.backends.sqlite3',
                    'NAME': str(source),
                },
            }):
                call_command(
                    'backup_database', output=str(backup), stdout=StringIO())

            self.assertEqual(read_marker(backup), 'source')
            connection = sqlite3.connect(backup)
            try:
                self.assertEqual(
                    connection.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            finally:
                connection.close()

    def test_restore_requires_confirmation_and_keeps_a_pre_restore_backup(self):
        with tempfile.TemporaryDirectory() as dossier:
            root = Path(dossier)
            active = root / 'active.sqlite3'
            backup = root / 'backup.sqlite3'
            create_database(active, 'current')
            create_database(backup, 'saved')

            with override_settings(
                DATABASES={
                    'default': {
                        'ENGINE': 'django.db.backends.sqlite3',
                        'NAME': str(active),
                    },
                },
                BASE_DIR=root,
            ):
                with self.assertRaises(CommandError):
                    call_command('restore_database', str(backup), stdout=StringIO())

                call_command(
                    'restore_database', str(backup), confirm=True, stdout=StringIO())

            self.assertEqual(read_marker(active), 'saved')
            avant = list((root / 'backups').glob('avant-restauration-*.sqlite3'))
            self.assertEqual(len(avant), 1)
            self.assertEqual(read_marker(avant[0]), 'current')


class DemoDataCommandTests(TestCase):
    @override_settings(DEBUG=True)
    def test_loads_idempotent_fictional_demo_data(self):
        sortie = StringIO()
        call_command('load_demo_data', stdout=sortie)

        self.assertEqual(Centre.objects.count(), 2)
        self.assertEqual(AgentCentre.objects.count(), 2)
        self.assertEqual(Candidature.objects.count(), 2)
        self.assertEqual(Donneur.objects.count(), 2)
        self.assertEqual(RendezVous.objects.count(), 2)
        self.assertEqual(DemandeModification.objects.count(), 1)
        self.assertIn('demo-agent-tunis', sortie.getvalue())

        call_command('load_demo_data', stdout=StringIO())
        self.assertEqual(Centre.objects.count(), 2)
        self.assertEqual(RendezVous.objects.count(), 2)

    @override_settings(DEBUG=False)
    def test_refuses_to_load_demo_data_when_debug_is_off(self):
        with self.assertRaises(CommandError):
            call_command('load_demo_data', stdout=StringIO())

        self.assertEqual(Centre.objects.count(), 0)


class PromouvoirAdminTests(TestCase):
    def test_un_compte_equipe_devient_superutilisateur(self):
        from django.contrib.auth import get_user_model
        utilisateur = get_user_model().objects.create_user('admin', password='x', is_staff=True)
        self.assertFalse(utilisateur.is_superuser)
        sortie = StringIO()
        call_command('promouvoir_admin', 'admin', stdout=sortie)
        utilisateur.refresh_from_db()
        self.assertTrue(utilisateur.is_staff and utilisateur.is_superuser)
        self.assertIn('accès à toute l\'administration', sortie.getvalue())

    def test_compte_inconnu(self):
        with self.assertRaises(CommandError):
            call_command('promouvoir_admin', 'fantome')