from django.urls import path

from . import views

urlpatterns = [
    path("", views.portal, name="portal"),
    path("acceso/", views.portal_acceso, name="portal_acceso"),
    path("evento/<str:evento_id>/", views.portal_evento, name="portal_evento"),
]
