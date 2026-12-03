from django.urls import include, path

from core import auth, media

urlpatterns = [
    # Personal de TicketDrams (administrador y organizadores)
    path("login/", auth.login_view, name="login"),
    path("logout/", auth.logout_view, name="logout"),
    path("panel/", include("gerencia.urls")),
    path("eventos/", include("eventos.urls")),
    path("ventas/", include("ventas.urls")),
    path("clientes/", include("clientes.urls")),
    path("organizadores/", include("organizadores.urls")),
    path("organizador/", include("organizadores.urls_portal")),
    # Imágenes guardadas en MongoDB
    path("media/<str:imagen_id>/", media.servir, name="media"),
    # Tienda pública (pantalla principal para los clientes)
    path("", include("tienda.urls")),
]

handler404 = "core.views.not_found"
