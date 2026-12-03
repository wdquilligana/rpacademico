from django.urls import path

from . import views

app_name = "tienda"
urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("evento/<str:codigo>/", views.evento, name="evento"),
    path("evento/<str:codigo>/comprar/", views.agregar, name="agregar"),
    path("pago/", views.pago, name="pago"),
    path("compra/<str:token>/", views.compra, name="compra"),
    path("compra/<str:token>/calendario.ics", views.calendario, name="calendario"),
    path("mis-entradas/", views.mis_entradas, name="mis_entradas"),
    path("mis-entradas/<str:codigo>/devolucion/", views.solicitar_devolucion, name="devolucion"),
    path("ayuda/", views.ayuda, name="ayuda"),
    path("cuenta/ingresar/", views.ingresar, name="ingresar"),
    path("cuenta/registro/", views.registro, name="registro"),
    path("cuenta/recuperar/", views.recuperar, name="recuperar"),
    path("cuenta/restablecer/<str:token>/", views.restablecer_clave, name="restablecer"),
    path("cuenta/salir/", views.salir, name="salir"),
    path("terminos/", views.terminos, name="terminos"),
]
