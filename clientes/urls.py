from django.urls import path

from . import views

app_name = "clientes"
urlpatterns = [
    path("", views.lista, name="lista"),
    path("nuevo/", views.nuevo, name="nuevo"),
    path("solicitudes/", views.solicitudes, name="solicitudes"),
    path("solicitudes/nueva/", views.nueva_solicitud, name="nueva_solicitud"),
    path("solicitudes/<str:solicitud_id>/", views.solicitud, name="solicitud"),
    path("solicitudes/<str:solicitud_id>/responder/", views.responder, name="responder"),
    path("<str:cliente_id>/", views.detalle, name="detalle"),
    path("<str:cliente_id>/editar/", views.editar, name="editar"),
]
