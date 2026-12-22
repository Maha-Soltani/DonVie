from django.contrib import admin
from django.urls import include, path

from candidatures import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('espace-donneur/', include('donneurs.urls')),
    path('centre/', include('centres.urls')),
    path('', include('comptes.urls')),
    path('', views.accueil, name='accueil'),
]