from django.urls import path

from . import views

app_name = "ventas"
urlpatterns = [
    path("", views.lista, name="lista"),
    path("nueva/", views.nueva, name="nueva"),
    path("acceso/", views.acceso, name="acceso"),
    path("transacciones/", views.transacciones, name="transacciones"),
    path("transferencias/", views.transferencias, name="transferencias"),
    path("transferencias/<str:codigo>/confirmar/", views.transferencia_confirmar, name="transferencia_confirmar"),
    path("transferencias/<str:codigo>/rechazar/", views.transferencia_rechazar, name="transferencia_rechazar"),
    path("correos/", views.correos, name="correos"),
    path("correos/<str:correo_id>/", views.correo_ver, name="correo_ver"),
    path("<str:codigo>/", views.detalle, name="detalle"),
    path("<str:codigo>/tickets/", views.tickets, name="tickets"),
    path("<str:codigo>/reembolsar/", views.reembolsar, name="reembolsar"),
]
