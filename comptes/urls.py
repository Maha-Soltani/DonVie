from django.contrib.auth.views import LogoutView
from django.urls import path

from .views import ChangerMotDePasseView, ConnexionView, mon_espace

urlpatterns = [
    path('connexion/', ConnexionView.as_view(), name='connexion'),
    path('deconnexion/', LogoutView.as_view(), name='deconnexion'),
    path('mot-de-passe/', ChangerMotDePasseView.as_view(), name='changer_mot_de_passe'),
    path('mon-espace/', mon_espace, name='mon_espace'),
]