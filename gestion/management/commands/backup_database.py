import sqlite3
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ._sqlite import copy_database, database_path, verify_database


class Command(BaseCommand):
    help = 'Crée une sauvegarde cohérente de la base SQLite DonVie.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--output',
            help='Chemin complet du fichier de sauvegarde (par défaut : backups/).',
        )

    def handle(self, *args, **options):
        source = database_path()
        if not source.is_file():
            raise CommandError(f'Base SQLite introuvable : {source}')

        if options['output']:
            destination = Path(options['output']).expanduser().resolve()
        else:
            horodatage = datetime.now().astimezone().strftime('%Y%m%d-%H%M%S')
            destination = (
                Path(settings.BASE_DIR) / 'backups'
                / f'donvie-{horodatage}.sqlite3'
            ).resolve()

        if destination == source:
            raise CommandError('Le fichier de sauvegarde ne peut pas remplacer la base.')
        if destination.exists():
            raise CommandError(f'Le fichier existe déjà : {destination}')

        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            copy_database(source, destination)
            verify_database(destination, require_donvie=True)
        except (OSError, sqlite3.Error, CommandError) as erreur:
            if destination.exists():
                destination.unlink()
            if isinstance(erreur, CommandError):
                raise
            raise CommandError(f'Échec de la sauvegarde : {erreur}') from erreur

        self.stdout.write(self.style.SUCCESS(
            f'Sauvegarde créée et vérifiée : {destination}'
        ))
