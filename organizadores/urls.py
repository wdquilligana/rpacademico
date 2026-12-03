from django.urls import path

from . import views

app_name = "organizadores"
urlpatterns = [
    path("", views.lista, name="lista"),
    path("nuevo/", views.nuevo, name="nuevo"),
    path("<str:usuario_id>/", views.detalle, name="detalle"),
    path("<str:usuario_id>/estado/", views.estado, name="estado"),
    path("<str:usuario_id>/eliminar/", views.eliminar, name="eliminar"),
]
