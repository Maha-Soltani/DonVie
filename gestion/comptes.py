from django.utils.crypto import get_random_string

# Sans caractères ambigus (0/O, 1/l/I) pour éviter les erreurs de recopie
ALPHABET = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'


def generer_mot_de_passe(longueur=10):
    """Mot de passe temporaire aléatoire, généré par Django (get_random_string)."""
    return get_random_string(longueur, allowed_chars=ALPHABET)


def nom_utilisateur(candidature):
    """L'identifiant du compte donneur est le numéro de CIN.

    Un identifiant est unique dans Django : il ne peut donc y avoir
    qu'un seul compte donneur par numéro de CIN.
    """
    return candidature.cin