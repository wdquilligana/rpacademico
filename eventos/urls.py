from django.urls import path

from . import views

app_name = "eventos"
urlpatterns = [
    path("", views.lista, name="lista"),
    path("nuevo/", views.nuevo, name="nuevo"),
    path("<str:evento_id>/", views.detalle, name="detalle"),
    path("<str:evento_id>/editar/", views.editar, name="editar"),
    path("<str:evento_id>/localidad/", views.localidad, name="localidad"),
    path("<str:evento_id>/aforo/", views.aforo, name="aforo"),
    path("<str:evento_id>/precio/", views.precio, name="precio"),
    path("<str:evento_id>/publicar/", views.publicar, name="publicar"),
    path("<str:evento_id>/cancelar/", views.cancelar, name="cancelar"),
    path("<str:evento_id>/reembolsar/", views.reembolsar_todas, name="reembolsar_todas"),
]
