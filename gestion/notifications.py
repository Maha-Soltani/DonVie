import re

from django.conf import settings
from django.core.mail import send_mail


def normaliser_telephone(numero):
    """Met un numéro tunisien au format international : +21612345678."""
    numero = re.sub(r'[^\d+]', '', numero)
    if numero.startswith('00216'):
        numero = '+216' + numero[5:]
    elif re.fullmatch(r'\d{8}', numero):
        numero = '+216' + numero
    return numero


def envoyer_email_identifiants(candidature, identifiant, mot_de_passe, lien):
    sujet = 'DonVie – Vos identifiants de connexion'
    message = (
        f'Bonjour {candidature.prenom} {candidature.nom},\n\n'
        'Votre candidature pour devenir donneur de sang a été acceptée. '
        'Merci pour votre engagement !\n\n'
        'Votre compte DonVie a été créé :\n'
        f'    Identifiant (votre numéro de CIN) : {identifiant}\n'
        f'    Mot de passe temporaire : {mot_de_passe}\n\n'
        f'Connectez-vous sur : {lien}\n\n'
        'Pour votre sécurité, vous devrez changer ce mot de passe lors de '
        'votre première connexion. Ne le communiquez à personne.\n\n'
        "L'équipe DonVie"
    )
    send_mail(sujet, message, settings.DEFAULT_FROM_EMAIL, [candidature.email])


def envoyer_sms(numero, texte):
    """Envoie un SMS. En développement, il est seulement affiché dans le terminal."""
    fournisseur = getattr(settings, 'SMS_FOURNISSEUR', 'console')

    if fournisseur == 'console':
        print(f'\n--- SMS (simulé) ---\nA : {numero}\n{texte}\n--------------------\n')
        return

    # Exemple avec Twilio (pip install twilio ; clés dans le fichier .env) :
    # if fournisseur == 'twilio':
    #     from twilio.rest import Client
    #     client = Client(settings.TWILIO_SID, settings.TWILIO_TOKEN)
    #     client.messages.create(to=numero, from_=settings.TWILIO_NUMERO, body=texte)
    #     return

    raise NotImplementedError(f'Fournisseur SMS inconnu : {fournisseur}')


def envoyer_sms_identifiants(candidature, identifiant, mot_de_passe):
    texte = (
        'DonVie : candidature acceptee. '
        f'Identifiant (CIN) : {identifiant} '
        f'Mot de passe temporaire : {mot_de_passe} '
        'Changez-le des la premiere connexion.'
    )
    envoyer_sms(normaliser_telephone(candidature.telephone), texte)