from django.urls import path

from . import views

urlpatterns = [
    path('', views.tableau, name='centre_tableau'),
    path('rendez-vous/', views.rendez_vous, name='centre_rdv'),
    path('rendez-vous/nouveau/', views.rendez_vous_nouveau, name='centre_rdv_nouveau'),
    path('rendez-vous/<int:pk>/statut/', views.rendez_vous_statut, name='centre_rdv_statut'),
    path('demandes/<int:pk>/', views.demande, name='centre_demande'),
    path('besoins/', views.besoins, name='centre_besoins'),
    path('besoins/nouveau/', views.besoin_nouveau, name='centre_besoin_nouveau'),
    path('besoins/<int:pk>/cloturer/', views.besoin_cloturer, name='centre_besoin_cloturer'),
    path('besoins/<int:pk>/supprimer/', views.besoin_supprimer, name='centre_besoin_supprimer'),
    path('demandes-don/', views.demandes_don, name='centre_demandes_don'),
    path('demandes-don/<int:pk>/', views.demande_don, name='centre_demande_don'),
]