"""Cuentas de los clientes de la tienda online (se registran solos)."""
import hashlib
import secrets
from datetime import timedelta
from functools import wraps
from urllib.parse import quote

from django.contrib.auth.hashers import check_password, make_password
from django.shortcuts import redirect

from core.db import get_db
from core.utils import ReglaNegocioError, ahora, oid

from .services import crear_cliente, validar_cliente

SESION = "cliente_id"


def registrar(data, password, confirmacion):
    """Crea la cuenta. Si el cliente ya compró en taquilla (sin contraseña), activa su cuenta existente."""
    errores = {}
    if len(password or "") < 8:
        errores["password"] = "La contraseña debe tener al menos 8 caracteres."
    elif password != confirmacion:
        errores["confirmacion"] = "Las contraseñas no coinciden."
    db = get_db()
    existente = db.clientes.find_one({"cedula": (data.get("cedula") or "").strip()})
    if existente and existente.get("password"):
        errores["cedula"] = "Ya existe una cuenta con esta cédula. Inicia sesión."
    if db.clientes.find_one({"email": (data.get("email") or "").strip().lower(), "password": {"$exists": True},
                             **({"_id": {"$ne": existente["_id"]}} if existente else {})}):
        errores["email"] = "Este correo ya está registrado. Inicia sesión."
    val = validar_cliente(data, existente["_id"] if existente else None)
    for k, v in val.items():
        errores.setdefault(k, v)
    if errores:
        raise ReglaNegocioError(next(iter(errores.values())), regla=errores)
    if existente:
        db.clientes.update_one({"_id": existente["_id"]}, {"$set": {
            "password": make_password(password), "email": data["email"].strip().lower(),
            "telefono": (data.get("telefono") or existente.get("telefono", "")).strip(), "cuenta_desde": ahora()}})
        return db.clientes.find_one({"_id": existente["_id"]})
    cliente = crear_cliente(data, "tienda-online", canal="online")
    db.clientes.update_one({"_id": cliente["_id"]}, {"$set": {"password": make_password(password), "cuenta_desde": ahora()}})
    return cliente


def autenticar(identificador, password):
    ident = (identificador or "").strip().lower()
    cliente = get_db().clientes.find_one({"$or": [{"email": ident}, {"cedula": ident}], "password": {"$exists": True}})
    if not cliente or not check_password(password or "", cliente["password"]):
        raise ReglaNegocioError("Correo o contraseña incorrectos.")
    if cliente.get("estado") != "activo":
        raise ReglaNegocioError("Tu cuenta está suspendida. Escríbenos a soporte.")
    return cliente


def iniciar_sesion(request, cliente):
    request.session[SESION] = str(cliente["_id"])


def cliente_actual(request):
    cid = request.session.get(SESION)
    return get_db().clientes.find_one({"_id": oid(cid)}) if cid else None


def requiere_cliente(vista):
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        request.cliente = cliente_actual(request)
        if not request.cliente:
            return redirect(f"/cuenta/ingresar/?next={quote(request.get_full_path())}")
        return vista(request, *args, **kwargs)

    return envoltura


# ---- Olvidé mi contraseña ----------------------------------------------------------
# El enlace lleva un token aleatorio; en MongoDB solo se guarda su hash SHA-256 y
# vence en 1 hora. Se usa una sola vez.

def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def solicitar_recuperacion(email, sitio):
    from core import correo

    cliente = get_db().clientes.find_one({"email": (email or "").strip().lower(), "password": {"$exists": True}})
    if not cliente:
        return None  # no revelamos si el correo existe
    token = secrets.token_urlsafe(32)
    get_db().clientes.update_one({"_id": cliente["_id"]}, {"$set": {"recuperacion": {
        "hash": _hash(token), "vence": ahora() + timedelta(hours=1)}}})
    correo.recuperar_contrasena(cliente, f"{sitio}/cuenta/restablecer/{token}/")
    return token


def cliente_por_token(token):
    c = get_db().clientes.find_one({"recuperacion.hash": _hash(token or "")})
    if not c or c["recuperacion"]["vence"] < ahora():
        return None
    return c


def restablecer(token, password, confirmacion):
    cliente = cliente_por_token(token)
    if not cliente:
        raise ReglaNegocioError("El enlace ya no es válido o venció. Pide uno nuevo.")
    if len(password or "") < 8:
        raise ReglaNegocioError("La contraseña debe tener al menos 8 caracteres.", regla={"password": "Mínimo 8 caracteres."})
    if password != confirmacion:
        raise ReglaNegocioError("Las contraseñas no coinciden.", regla={"confirmacion": "Las contraseñas no coinciden."})
    get_db().clientes.update_one({"_id": cliente["_id"]}, {"$set": {"password": make_password(password)},
                                                           "$unset": {"recuperacion": ""}})
    return cliente
