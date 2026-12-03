"""Módulo Clientes y atención al cliente.

Clientes: registro (desde la tienda online o la taquilla) con cédula validada.
Atención: solicitudes de reembolso, reclamos y consultas. Aprobar un reembolso
ejecuta la transacción del módulo de Ventas, que devuelve los cupos al
inventario del evento y anula los tickets.
"""
import re

from pymongo.errors import DuplicateKeyError

from core.db import get_db, siguiente_codigo
from core.utils import ReglaNegocioError, ahora, cedula_valida, oid

TIPOS_SOLICITUD = {
    "reembolso": "Reembolso",
    "reclamo": "Reclamo",
    "cambio_datos": "Cambio de datos",
    "consulta": "Consulta",
}


# ---- Clientes ------------------------------------------------------------------

def validar_cliente(data, cliente_id=None):
    errores = {}
    cedula = (data.get("cedula") or "").strip()
    if not cedula_valida(cedula):
        errores["cedula"] = "La cédula no es válida. Verifica los 10 dígitos."
    else:
        filtro = {"cedula": cedula}
        if cliente_id:
            filtro["_id"] = {"$ne": oid(cliente_id)}
        if get_db().clientes.find_one(filtro):
            errores["cedula"] = "Ya existe un cliente con esta cédula."
    if not (data.get("nombres") or "").strip():
        errores["nombres"] = "Escribe los nombres."
    if not (data.get("apellidos") or "").strip():
        errores["apellidos"] = "Escribe los apellidos."
    email = (data.get("email") or "").strip()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        errores["email"] = "Escribe un correo válido: ahí llegan las entradas."
    return errores


def _doc_cliente(data):
    return {
        "cedula": data["cedula"].strip(),
        "nombres": data["nombres"].strip().title(),
        "apellidos": data["apellidos"].strip().title(),
        "email": data["email"].strip().lower(),
        "telefono": (data.get("telefono") or "").strip(),
        "ciudad": (data.get("ciudad") or "Quito").strip(),
    }


def crear_cliente(data, usuario, canal="taquilla", fecha=None):
    errores = validar_cliente(data)
    if errores:
        raise ReglaNegocioError(next(iter(errores.values())), regla=errores)
    doc = _doc_cliente(data)
    doc.update({"codigo": siguiente_codigo("CLI", 5), "estado": "activo", "canal_registro": canal,
                "fecha_registro": fecha or ahora(), "creado_por": usuario})
    try:
        doc["_id"] = get_db().clientes.insert_one(doc).inserted_id
    except DuplicateKeyError as exc:
        raise ReglaNegocioError("Ya existe un cliente con esta cédula.") from exc
    return doc


def actualizar_cliente(cliente_id, data):
    errores = validar_cliente(data, cliente_id)
    if errores:
        raise ReglaNegocioError(next(iter(errores.values())), regla=errores)
    get_db().clientes.update_one({"_id": oid(cliente_id)}, {"$set": _doc_cliente(data)})


def obtener_o_crear(data, usuario, canal="online", fecha=None):
    """Para la tienda: si la cédula ya existe se reutiliza el cliente y se actualiza su contacto."""
    db = get_db()
    existente = db.clientes.find_one({"cedula": (data.get("cedula") or "").strip()})
    if existente:
        cambios = {k: data[k].strip() for k in ("email", "telefono") if (data.get(k) or "").strip()}
        if cambios:
            db.clientes.update_one({"_id": existente["_id"]}, {"$set": cambios})
            existente.update(cambios)
        return existente
    return crear_cliente(data, usuario, canal, fecha)


def buscar(texto=""):
    filtro = {}
    if texto:
        patron = {"$regex": re.escape(texto.strip()), "$options": "i"}
        filtro["$or"] = [{"nombres": patron}, {"apellidos": patron}, {"cedula": patron},
                         {"email": patron}, {"codigo": patron}]
    return list(get_db().clientes.find(filtro).sort("apellidos", 1))


# ---- Solicitudes de atención ------------------------------------------------------

def crear_solicitud(cliente_id, tipo, asunto, detalle, usuario, venta_codigo="", prioridad="media", fecha=None):
    db = get_db()
    cliente = db.clientes.find_one({"_id": oid(cliente_id)})
    if not cliente:
        raise ReglaNegocioError("Selecciona un cliente válido.")
    if tipo not in TIPOS_SOLICITUD:
        raise ReglaNegocioError("Selecciona el tipo de solicitud.")
    if not (asunto or "").strip():
        raise ReglaNegocioError("Escribe el asunto de la solicitud.")
    venta = None
    if venta_codigo:
        venta = db.ventas.find_one({"codigo": venta_codigo.strip().upper()})
        if not venta or venta["cliente_id"] != cliente["_id"]:
            raise ReglaNegocioError("La compra indicada no existe o no pertenece a este cliente.")
    if tipo == "reembolso" and not venta:
        raise ReglaNegocioError("Para un reembolso indica el código de la compra (V-…).")
    fecha = fecha or ahora()
    doc = {
        "codigo": siguiente_codigo("SOL", 5),
        "cliente_id": cliente["_id"],
        "venta_id": venta["_id"] if venta else None,
        "tipo": tipo,
        "asunto": asunto.strip(),
        "detalle": (detalle or "").strip(),
        "prioridad": prioridad if prioridad in ("alta", "media", "baja") else "media",
        "estado": "abierta",
        "fecha": fecha,
        "creado_por": usuario,
        "mensajes": [{"fecha": fecha, "autor": f"{cliente['nombres']} {cliente['apellidos']}", "texto": (detalle or asunto).strip(), "cliente": True}],
    }
    doc["_id"] = db.solicitudes.insert_one(doc).inserted_id
    return doc


def _solicitud(solicitud_id):
    sol = get_db().solicitudes.find_one({"_id": oid(solicitud_id)})
    if not sol:
        raise ReglaNegocioError("La solicitud no existe.")
    return sol


def responder(solicitud_id, usuario, texto, nuevo_estado=None, fecha=None):
    sol = _solicitud(solicitud_id)
    if sol["estado"] in ("resuelta", "rechazada"):
        raise ReglaNegocioError("La solicitud ya está cerrada.")
    if not (texto or "").strip():
        raise ReglaNegocioError("Escribe la respuesta para el cliente.")
    fecha = fecha or ahora()
    cambios = {"estado": nuevo_estado or "en_proceso"}
    if cambios["estado"] in ("resuelta", "rechazada"):
        cambios["fecha_cierre"] = fecha
    if not sol.get("fecha_primera_respuesta"):
        cambios["fecha_primera_respuesta"] = fecha
    get_db().solicitudes.update_one({"_id": sol["_id"]}, {
        "$set": cambios,
        "$push": {"mensajes": {"fecha": fecha, "autor": usuario, "texto": texto.strip(), "cliente": False}}})
    from core import correo

    correo.respuesta_solicitud(sol, texto.strip())


def aprobar_reembolso(solicitud_id, usuario, fecha=None):
    """Integración: la atención al cliente dispara la transacción de reembolso del módulo de Ventas."""
    from ventas.services import reembolsar

    sol = _solicitud(solicitud_id)
    if sol["tipo"] != "reembolso" or not sol.get("venta_id"):
        raise ReglaNegocioError("Esta solicitud no es un reembolso.")
    if sol["estado"] in ("resuelta", "rechazada"):
        raise ReglaNegocioError("La solicitud ya está cerrada.")
    tx = reembolsar(sol["venta_id"], usuario, f"Solicitud {sol['codigo']}: {sol['asunto']}", fecha=fecha,
                    solicitud_id=sol["_id"])
    responder(sol["_id"], usuario, f"Reembolso aprobado y procesado (transacción {tx['codigo']}). "
                                   "El valor se acredita en 3 a 5 días hábiles.", "resuelta", fecha)
    return tx
