import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connections

from ._sqlite import copy_database, database_path, verify_database


class Command(BaseCommand):
    help = (
        'Restaure une sauvegarde SQLite après confirmation. '
        'Arrêtez le serveur avant l’opération.'
    )

    def add_arguments(self, parser):
        parser.add_argument('backup', help='Chemin du fichier SQLite à restaurer.')
        parser.add_argument(
            '--confirm',
            action='store_true',
            help='Confirme le remplacement de la base actuelle.',
        )

    def handle(self, *args, **options):
        if not options['confirm']:
            raise CommandError(
                'Restauration annulée. Ajoutez --confirm pour remplacer la base.'
            )

        source = Path(options['backup']).expanduser().resolve()
        target = database_path()
        if not source.is_file():
            raise CommandError(f'Sauvegarde introuvable : {source}')
        if source == target:
            raise CommandError('La sauvegarde doit être différente de la base active.')
        verify_database(source, require_donvie=True)

        backup_path = None
        if target.is_file():
            horodatage = datetime.now().astimezone().strftime('%Y%m%d-%H%M%S')
            backup_path = (
                Path(settings.BASE_DIR) / 'backups'
                / f'avant-restauration-{horodatage}.sqlite3'
            ).resolve()
            call_command('backup_database', output=str(backup_path))

        target.parent.mkdir(parents=True, exist_ok=True)
        temporaire = target.with_name(
            f'{target.name}.restore-{uuid.uuid4().hex}.tmp'
        )
        try:
            connections.close_all()
            copy_database(source, temporaire)
            verify_database(temporaire, require_donvie=True)
            temporaire.replace(target)
        except (OSError, sqlite3.Error, CommandError) as erreur:
            if isinstance(erreur, CommandError):
                raise
            raise CommandError(f'Échec de la restauration : {erreur}') from erreur
        finally:
            connections.close_all()
            if temporaire.exists():
                temporaire.unlink()

        if backup_path:
            self.stdout.write(f'Ancienne base sauvegardée : {backup_path}')
        self.stdout.write(self.style.SUCCESS(
            f'Base restaurée et vérifiée depuis : {source}'
        ))
