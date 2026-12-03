"""Acceso al sistema.

Hay dos tipos de cuenta:

* Personal de TicketDrams (colección `usuarios`), en /login/
    admin       -> Administrador: ve y gestiona todo; es el único que crea,
                   desactiva y reactiva las cuentas de los organizadores.
    organizador -> Organizador del evento (proveedor): solo ve su portal con
                   sus eventos, sus ventas y el control de acceso de su evento.
* Clientes que compran (colección `clientes`), en /cuenta/ingresar/:
  se registran solos desde la tienda.
"""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.hashers import check_password, make_password
from django.shortcuts import redirect, render
from django.urls import reverse

from .db import get_db
from .utils import ahora

ROLES = {
    "admin": "Administrador",
    "organizador": "Organizador de eventos",
}

# Rutas del ERP interno (requieren usuario del personal)
RUTAS_INTERNAS = ("/panel", "/eventos", "/ventas", "/clientes", "/organizadores", "/organizador/")
PORTAL_ORGANIZADOR = ("/organizador/", "/logout/", "/static/", "/media/")


def _inicio_por_rol(rol):
    return "/organizador/" if rol == "organizador" else "/panel/"


class LoginRequiredMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.usuario = request.session.get("usuario")
        ruta = request.path
        if ruta.startswith(RUTAS_INTERNAS):
            if not request.usuario:
                return redirect(f"{reverse('login')}?next={ruta}")
            if request.usuario["rol"] == "organizador" and not ruta.startswith(PORTAL_ORGANIZADOR):
                return redirect("/organizador/")
        return self.get_response(request)


def requiere_rol(*roles):
    """Restringe una vista a ciertos roles (el administrador siempre puede)."""

    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            rol = (request.usuario or {}).get("rol")
            if rol != "admin" and rol not in roles:
                messages.error(request, "Tu cuenta no tiene permiso para esta acción. Solo el administrador puede hacerla.")
                return redirect(request.META.get("HTTP_REFERER") or _inicio_por_rol(rol))
            return vista(request, *args, **kwargs)

        return envoltura

    return decorador


def tiene_rol(request, *roles):
    rol = (request.usuario or {}).get("rol")
    return rol == "admin" or rol in roles


def crear_usuario(username, nombre, rol, password, **extra):
    get_db().usuarios.update_one(
        {"username": username},
        {"$set": {"nombre": nombre, "rol": rol, "password": make_password(password), "activo": True, **extra},
         "$setOnInsert": {"fecha_creacion": ahora()}},
        upsert=True,
    )


def login_view(request):
    if request.usuario:
        return redirect(_inicio_por_rol(request.usuario["rol"]))
    error = None
    if request.method == "POST":
        username = request.POST.get("username", "").strip().lower()
        password = request.POST.get("password", "")
        user = get_db().usuarios.find_one({"username": username})
        if user and check_password(password, user["password"]):
            if not user.get("activo", True):
                error = "Tu cuenta está desactivada. Comunícate con el administrador de TicketDrams para reactivarla."
            else:
                request.session["usuario"] = {
                    "username": user["username"], "nombre": user["nombre"], "rol": user["rol"],
                    "rol_nombre": ROLES[user["rol"]], "empresa": user.get("empresa", ""), "id": str(user["_id"]),
                }
                get_db().usuarios.update_one({"_id": user["_id"]}, {"$set": {"ultimo_ingreso": ahora()}})
                messages.success(request, f"Bienvenido, {user['nombre'].split()[0]}.")
                destino = request.GET.get("next") or _inicio_por_rol(user["rol"])
                if not destino.startswith("/") or destino.startswith("//") or destino.startswith(("/login", "/logout")):
                    destino = _inicio_por_rol(user["rol"])
                if user["rol"] == "organizador" and not destino.startswith("/organizador/"):
                    destino = "/organizador/"
                return redirect(destino)
        else:
            error = "Usuario o contraseña incorrectos. Revisa los datos e intenta de nuevo."
    afiches = [e["imagen_id"] for e in get_db().eventos.find({"imagen_id": {"$exists": True}}, {"imagen_id": 1}).limit(12)]
    return render(request, "auth/login.html", {"error": error, "afiches": (afiches * 3)[:18] if afiches else []})


def logout_view(request):
    request.session.pop("usuario", None)
    return redirect("login")
