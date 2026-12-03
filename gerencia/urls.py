from django.urls import path

from . import views

urlpatterns = [
    path("", views.panel, name="panel"),
    path("precios/", views.precios, name="precios"),
    path("precios/guardar/", views.guardar, name="guardar_decision"),
    path("precios/aplicar/", views.aplicar, name="aplicar_precio"),
]
