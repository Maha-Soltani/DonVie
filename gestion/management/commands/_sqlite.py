import sqlite3
from pathlib import Path

from django.conf import settings
from django.core.management.base import CommandError


TABLES_DONVIE = {
    'django_migrations',
    'auth_user',
    'candidatures_candidature',
    'centres_centre',
    'centres_agentcentre',
    'donneurs_donneur',
    'donneurs_rendezvous',
    'donneurs_demandemodification',
}


def database_path():
    configuration = settings.DATABASES['default']
    if configuration['ENGINE'] != 'django.db.backends.sqlite3':
        raise CommandError('Cette commande ne prend en charge que SQLite.')
    if configuration['NAME'] == ':memory:':
        raise CommandError('La base SQLite doit être un fichier sur disque.')
    return Path(configuration['NAME']).expanduser().resolve()


def verify_database(path, require_donvie=False):
    try:
        connection = sqlite3.connect(str(path))
    except sqlite3.Error as erreur:
        raise CommandError(f'Impossible de lire la base SQLite : {erreur}') from erreur

    try:
        try:
            result = connection.execute('PRAGMA integrity_check').fetchone()
            if not result or result[0] != 'ok':
                raise CommandError(f'La base SQLite est invalide : {result!r}.')

            if require_donvie:
                tables = {
                    row[0] for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'")
                }
                missing = TABLES_DONVIE - tables
                if missing:
                    raise CommandError(
                        'Ce fichier ne contient pas le schéma DonVie attendu : '
                        + ', '.join(sorted(missing))
                    )
        except sqlite3.Error as erreur:
            raise CommandError(f'Base SQLite illisible : {erreur}') from erreur
    finally:
        connection.close()


def copy_database(source, destination):
    source_connection = sqlite3.connect(str(source), timeout=30)
    destination_connection = sqlite3.connect(str(destination), timeout=30)
    try:
        source_connection.backup(destination_connection)
    finally:
        destination_connection.close()
        source_connection.close()
