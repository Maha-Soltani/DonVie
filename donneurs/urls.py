from django.urls import path

from . import views

urlpatterns = [
    path('', views.accueil_donneur, name='donneur_accueil'),
    path('profil/', views.profil, name='donneur_profil'),
    path('rendez-vous/', views.mes_rendez_vous, name='donneur_rdv'),
    path('rendez-vous/<int:pk>/modification/', views.demander_modification,
         name='donneur_demande'),
    path('profil/modifier/', views.profil_modifier, name='donneur_profil_modifier'),
    path('besoins/<int:pk>/donner/', views.donner, name='donneur_donner'),
    path('demandes-don/<int:pk>/annuler/', views.annuler_demande_don,
         name='donneur_demande_don_annuler'),
    path('statistiques/', views.statistiques_donneur, name='donneur_stats'),
]