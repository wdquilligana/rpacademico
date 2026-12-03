"""Cuentas de organizadores (proveedores que contratan a TicketDrams para vender su evento).

Solo el administrador las crea, desactiva o reactiva. El organizador no puede
registrarse por su cuenta y, al terminar su evento, el administrador desactiva
la cuenta hasta que vuelva a contratar el servicio.
"""
import re

from django.contrib.auth.hashers import make_password

from core.db import get_db
from core.utils import ReglaNegocioError, ahora, oid
from eventos.services import resumir


def _validar(data, usuario_id=None):
    errores = {}
    username = (data.get("username") or "").strip().lower()
    if not re.match(r"^[a-z0-9._-]{4,30}$", username):
        errores["username"] = "Usa de 4 a 30 letras minúsculas, números, punto o guion (sin espacios)."
    else:
        filtro = {"username": username}
        if usuario_id:
            filtro["_id"] = {"$ne": oid(usuario_id)}
        if get_db().usuarios.find_one(filtro):
            errores["username"] = "Ese usuario ya existe."
    if not (data.get("nombre") or "").strip():
        errores["nombre"] = "Escribe el nombre del responsable."
    if not (data.get("empresa") or "").strip():
        errores["empresa"] = "Escribe la productora o empresa organizadora."
    return errores


def crear(data, password, admin, fecha=None):
    errores = _validar(data)
    if len(password or "") < 8:
        errores["password"] = "La contraseña temporal debe tener al menos 8 caracteres."
    if errores:
        raise ReglaNegocioError(next(iter(errores.values())), regla=errores)
    doc = {"username": data["username"].strip().lower(), "nombre": data["nombre"].strip(), "rol": "organizador",
           "empresa": data["empresa"].strip(), "email": (data.get("email") or "").strip().lower(),
           "telefono": (data.get("telefono") or "").strip(), "ruc": (data.get("ruc") or "").strip(),
           "password": make_password(password), "activo": True, "creado_por": admin,
           "fecha_creacion": fecha or ahora(), "historial": [{"fecha": fecha or ahora(), "usuario": admin, "accion": "Cuenta creada"}]}
    doc["_id"] = get_db().usuarios.insert_one(doc).inserted_id
    return doc


def actualizar(usuario_id, data, admin, password=""):
    errores = _validar(data, usuario_id)
    if password and len(password) < 8:
        errores["password"] = "La nueva contraseña debe tener al menos 8 caracteres."
    if errores:
        raise ReglaNegocioError(next(iter(errores.values())), regla=errores)
    cambios = {k: (data.get(k) or "").strip() for k in ("nombre", "empresa", "email", "telefono", "ruc")}
    cambios["username"] = data["username"].strip().lower()
    if password:
        cambios["password"] = make_password(password)
    db = get_db()
    db.usuarios.update_one({"_id": oid(usuario_id), "rol": "organizador"}, {"$set": cambios, "$push": {
        "historial": {"fecha": ahora(), "usuario": admin, "accion": "Datos actualizados" + (" y contraseña restablecida" if password else "")}}})
    db.eventos.update_many({"organizador_id": oid(usuario_id)}, {"$set": {"organizador": cambios["empresa"]}})


def cambiar_estado(usuario_id, activo, admin, motivo="", fecha=None):
    db = get_db()
    u = db.usuarios.find_one({"_id": oid(usuario_id), "rol": "organizador"})
    if not u:
        raise ReglaNegocioError("El organizador no existe.")
    if not activo:
        pendientes = [e for e in db.eventos.find({"organizador_id": u["_id"], "estado": "publicado", "fecha": {"$gt": ahora()}})]
        if pendientes:
            raise ReglaNegocioError(f"No se puede desactivar: tiene {len(pendientes)} evento(s) en venta. "
                                    "Desactiva la cuenta cuando sus eventos terminen.")
    db.usuarios.update_one({"_id": u["_id"]}, {"$set": {"activo": activo}, "$push": {"historial": {
        "fecha": fecha or ahora(), "usuario": admin, "accion": "Cuenta reactivada" if activo else "Cuenta desactivada",
        "detalle": motivo}}})


def eliminar(usuario_id):
    db = get_db()
    u = db.usuarios.find_one({"_id": oid(usuario_id), "rol": "organizador"})
    if not u:
        raise ReglaNegocioError("El organizador no existe.")
    if db.eventos.count_documents({"organizador_id": u["_id"]}):
        raise ReglaNegocioError("No se puede eliminar porque tiene eventos con historial de ventas. Desactívala en su lugar.")
    db.usuarios.delete_one({"_id": u["_id"]})


def resumen(usuario):
    """Eventos y ventas de un organizador (lo que ve en su portal)."""
    db = get_db()
    eventos = [resumir(e) for e in db.eventos.find({"organizador_id": usuario["_id"]}).sort("fecha", -1)]
    ids = [e["_id"] for e in eventos]
    ventas = list(db.ventas.find({"evento_id": {"$in": ids}, "estado": "pagada"}))
    por_evento = {}
    for v in ventas:
        d = por_evento.setdefault(v["evento_id"], {"entradas": 0, "liquidar_c": 0, "compras": 0})
        d["entradas"] += v["cantidad"]
        d["liquidar_c"] += v["subtotal_c"]
        d["compras"] += 1
    for e in eventos:
        e["stats"] = por_evento.get(e["_id"], {"entradas": 0, "liquidar_c": 0, "compras": 0})
        e["ingresados"] = db.tickets.count_documents({"evento_id": e["_id"], "estado": "usado"})
    return {"eventos": eventos, "entradas": sum(v["cantidad"] for v in ventas),
            "liquidar_c": sum(v["subtotal_c"] for v in ventas), "compras": len(ventas),
            "activos": [e for e in eventos if e["estado_visible"] in ("publicado", "agotado")]}
