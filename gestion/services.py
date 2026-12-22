"""Création des comptes donneurs et envoi des identifiants (utilisé par l'administration)."""
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.urls import reverse

from candidatures.models import Candidature
from donneurs.models import Donneur

from .comptes import generer_mot_de_passe, nom_utilisateur
from .notifications import envoyer_email_identifiants, envoyer_sms_identifiants

User = get_user_model()


class ErreurCompte(Exception):
    """Le compte ne peut pas être créé (message lisible par l'administrateur)."""


def creer_ou_renouveler_compte(candidature):
    """Crée le compte donneur d'une candidature acceptée, ou renouvelle son mot de passe.

    Retourne (donneur, mot_de_passe_temporaire).
    """
    if candidature.statut != Candidature.Statut.ACCEPTEE:
        raise ErreurCompte('Le compte ne peut être créé que pour une candidature acceptée.')

    mot_de_passe = generer_mot_de_passe()
    try:
        with transaction.atomic():
            donneur = (Donneur.objects.select_related('utilisateur')
                       .filter(candidature=candidature).first())
            if donneur is None:
                # Identifiant = numéro de CIN. Il est unique : un seul compte par CIN.
                utilisateur = User.objects.create_user(
                    username=nom_utilisateur(candidature),
                    email=candidature.email,
                    password=mot_de_passe,
                    first_name=candidature.prenom,
                    last_name=candidature.nom,
                )
                donneur = Donneur.objects.create(
                    utilisateur=utilisateur, candidature=candidature)
            else:
                # Compte déjà créé : nouveau mot de passe temporaire
                donneur.utilisateur.set_password(mot_de_passe)
                donneur.utilisateur.save()
                donneur.mot_de_passe_temporaire = True
                donneur.save()
    except IntegrityError:
        raise ErreurCompte('Un compte donneur existe déjà pour ce numéro de CIN.')
    return donneur, mot_de_passe


def envoyer_identifiants(request, candidature):
    """Crée (ou renouvelle) le compte puis envoie les identifiants par email et SMS.

    Retourne (succes, message). Le compte existe même si l'envoi échoue :
    l'administrateur peut alors renvoyer les identifiants.
    """
    try:
        donneur, mot_de_passe = creer_ou_renouveler_compte(candidature)
    except ErreurCompte as erreur:
        return False, str(erreur)

    identifiant = donneur.utilisateur.username
    lien = request.build_absolute_uri(reverse('accueil'))
    echecs = []
    try:
        envoyer_email_identifiants(candidature, identifiant, mot_de_passe, lien)
    except Exception as erreur:
        echecs.append(f'email ({erreur})')
    try:
        envoyer_sms_identifiants(candidature, identifiant, mot_de_passe)
    except Exception as erreur:
        echecs.append(f'SMS ({erreur})')

    nom = f'{candidature.prenom} {candidature.nom}'
    if echecs:
        return False, (f'Compte enregistré pour {nom}, mais l’envoi a échoué : '
                       + ' ; '.join(echecs) + '. Utilisez « Renvoyer les identifiants ».')
    return True, f'Compte donneur prêt : identifiants envoyés à {nom} par email et SMS.'