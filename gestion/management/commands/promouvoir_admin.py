from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = (
        "Donne à un compte existant l'accès complet à l'administration "
        "(équipe + superutilisateur). Exemple : python manage.py promouvoir_admin admin"
    )

    def add_arguments(self, parser):
        parser.add_argument('identifiant', help="Identifiant (username) du compte à promouvoir")

    def handle(self, *args, **options):
        utilisateur_modele = get_user_model()
        try:
            utilisateur = utilisateur_modele.objects.get(username=options['identifiant'])
        except utilisateur_modele.DoesNotExist:
            raise CommandError(f"Aucun compte « {options['identifiant']} ».")
        utilisateur.is_staff = True
        utilisateur.is_superuser = True
        utilisateur.is_active = True
        utilisateur.save(update_fields=['is_staff', 'is_superuser', 'is_active'])
        self.stdout.write(self.style.SUCCESS(
            f"« {utilisateur.username} » a maintenant accès à toute l'administration."))
        