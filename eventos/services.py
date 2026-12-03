"""Módulo Eventos e inventario de entradas.

Cada evento guarda sus localidades (General, VIP, Palco…) con precio, aforo,
vendidas y disponibles. El inventario solo cambia por operaciones del TPS:
una venta descuenta cupos y un reembolso los devuelve (ver ventas/services.py).
"""
import re
from datetime import timedelta

from django.conf import settings

from core.db import get_db, siguiente_codigo
from core.ledger import registrar
from core.utils import ReglaNegocioError, ahora, formato_dinero, oid

CATEGORIAS = ["Concierto", "Deporte", "Teatro", "Festival", "Stand-up", "Cultural"]


def _evento(evento_id):
    ev = get_db().eventos.find_one({"_id": oid(evento_id)})
    if not ev:
        raise ReglaNegocioError("El evento no existe.")
    return ev


def validar_evento(data, nuevo=True):
    errores = {}
    if not (data.get("nombre") or "").strip():
        errores["nombre"] = "Escribe el nombre del evento."
    if data.get("categoria") not in CATEGORIAS:
        errores["categoria"] = "Elige una categoría."
    fecha = data.get("fecha")
    if not fecha:
        errores["fecha"] = "Indica la fecha y hora del evento."
    elif nuevo and fecha < ahora() + timedelta(days=1):
        errores["fecha"] = "El evento debe programarse con al menos 24 horas de anticipación."
    if not (data.get("recinto") or "").strip():
        errores["recinto"] = "Indica el lugar del evento."
    return errores


def crear_evento(data, usuario, fecha_registro=None):
    errores = validar_evento(data)
    if errores:
        raise ReglaNegocioError(next(iter(errores.values())), regla=errores)
    doc = {
        "codigo": siguiente_codigo("EVT", 4),
        "nombre": data["nombre"].strip(),
        "categoria": data["categoria"],
        "descripcion": (data.get("descripcion") or "").strip(),
        "organizador": (data.get("organizador") or "").strip(),
        "organizador_id": oid(data.get("organizador_id")) if data.get("organizador_id") else None,
        "recinto": data["recinto"].strip(),
        "ciudad": (data.get("ciudad") or "Quito").strip(),
        "tipo_recinto": data.get("plano") or None,
        "fecha": data["fecha"],
        "estado": "borrador",
        "localidades": [],
        "creado_por": usuario,
        "fecha_creacion": fecha_registro or ahora(),
    }
    doc["_id"] = get_db().eventos.insert_one(doc).inserted_id
    return doc


def actualizar_evento(evento_id, data):
    ev = _evento(evento_id)
    if ev["estado"] in ("cancelado",):
        raise ReglaNegocioError("No se puede editar un evento cancelado.")
    errores = validar_evento(data, nuevo=ev["estado"] == "borrador")
    if errores:
        raise ReglaNegocioError(next(iter(errores.values())), regla=errores)
    campos = {k: (data.get(k) or "").strip() for k in ("nombre", "descripcion", "organizador", "recinto", "ciudad")}
    if data.get("plano"):
        campos["tipo_recinto"] = data["plano"]
    campos.update({"categoria": data["categoria"], "fecha": data["fecha"],
                   "organizador_id": oid(data.get("organizador_id")) if data.get("organizador_id") else None})
    get_db().eventos.update_one({"_id": ev["_id"]}, {"$set": campos})


def poner_afiche(evento_id, contenido, mime, nombre="", usuario=""):
    from core.media import guardar_imagen

    ev = _evento(evento_id)
    img = guardar_imagen(contenido, mime, nombre, usuario)
    get_db().eventos.update_one({"_id": ev["_id"]}, {"$set": {"imagen_id": img}})
    if ev.get("imagen_id"):
        get_db().imagenes.delete_one({"_id": ev["imagen_id"]})
    return img


def _codigo_localidad(nombre):
    base = re.sub(r"[^A-Z]", "", nombre.upper().replace("Í", "I").replace("Á", "A"))[:3] or "LOC"
    return base


def agregar_localidad(evento_id, nombre, precio_c, aforo, precio_min_c=None):
    ev = _evento(evento_id)
    if ev["estado"] in ("cancelado", "finalizado"):
        raise ReglaNegocioError("No se pueden agregar localidades a este evento.")
    nombre = (nombre or "").strip()
    if not nombre:
        raise ReglaNegocioError("Escribe el nombre de la localidad.")
    if aforo <= 0:
        raise ReglaNegocioError("El aforo debe ser mayor que cero.")
    if precio_c <= 0:
        raise ReglaNegocioError("El precio debe ser mayor que cero.")
    precio_min_c = precio_min_c if precio_min_c is not None else int(precio_c * 0.6)
    if precio_min_c > precio_c:
        raise ReglaNegocioError("El precio mínimo no puede ser mayor que el precio de venta.")
    if any(l["nombre"].lower() == nombre.lower() for l in ev["localidades"]):
        raise ReglaNegocioError("Ya existe una localidad con ese nombre en el evento.")
    codigo = _codigo_localidad(nombre)
    usados = {l["codigo"] for l in ev["localidades"]}
    n = 2
    while codigo in usados:
        codigo = f"{_codigo_localidad(nombre)[:2]}{n}"
        n += 1
    loc = {"codigo": codigo, "nombre": nombre, "precio_c": int(precio_c), "precio_base_c": int(precio_c),
           "precio_min_c": int(precio_min_c), "aforo": int(aforo), "vendidas": 0, "disponibles": int(aforo)}
    get_db().eventos.update_one({"_id": ev["_id"]}, {"$push": {"localidades": loc}})
    return loc


def ajustar_aforo(evento_id, codigo, nuevo_aforo):
    ev = _evento(evento_id)
    loc = next((l for l in ev["localidades"] if l["codigo"] == codigo), None)
    if not loc:
        raise ReglaNegocioError("La localidad no existe.")
    if nuevo_aforo < loc["vendidas"]:
        raise ReglaNegocioError(f"El aforo no puede ser menor que las {loc['vendidas']} entradas ya vendidas.")
    if loc.get("ocupados") and max(loc["ocupados"]) > nuevo_aforo:
        raise ReglaNegocioError(f"El asiento N.º {max(loc['ocupados'])} ya está vendido: el aforo no puede ser menor.")
    get_db().eventos.update_one(
        {"_id": ev["_id"], "localidades.codigo": codigo},
        {"$set": {"localidades.$.aforo": nuevo_aforo, "localidades.$.disponibles": nuevo_aforo - loc["vendidas"]}})


def publicar(evento_id, usuario, fecha=None):
    ev = _evento(evento_id)
    if ev["estado"] != "borrador":
        raise ReglaNegocioError("Solo se pueden publicar eventos en borrador.")
    if not ev["localidades"]:
        raise ReglaNegocioError("Agrega al menos una localidad con precio y aforo antes de publicar.")
    if ev["fecha"] <= (fecha or ahora()):
        raise ReglaNegocioError("La fecha del evento ya pasó. Actualízala antes de publicar.")
    get_db().eventos.update_one({"_id": ev["_id"]}, {"$set": {
        "estado": "publicado", "fecha_publicacion": fecha or ahora(), "publicado_por": usuario}})


def cancelar(evento_id, usuario, motivo, fecha=None):
    ev = _evento(evento_id)
    if ev["estado"] not in ("borrador", "publicado"):
        raise ReglaNegocioError("Este evento ya no se puede cancelar.")
    if not (motivo or "").strip():
        raise ReglaNegocioError("Escribe el motivo de la cancelación.")
    get_db().eventos.update_one({"_id": ev["_id"]}, {"$set": {
        "estado": "cancelado", "motivo_cancelacion": motivo.strip(), "fecha_cancelacion": fecha or ahora(),
        "cancelado_por": usuario}})
    from ventas.services import rechazar_transferencia

    for v in get_db().ventas.find({"evento_id": ev["_id"], "estado": "pendiente"}, {"_id": 1}):
        rechazar_transferencia(v["_id"], usuario, "el evento fue cancelado, no realices la transferencia", fecha)


def cambiar_precio(evento_id, codigo, nuevo_precio_c, usuario, motivo="", fecha=None):
    """Cambia el precio de una localidad (lo usa también el DSS al aplicar una estrategia)."""
    ev = _evento(evento_id)
    if ev["estado"] != "publicado":
        raise ReglaNegocioError("Solo se puede cambiar el precio de eventos en venta.")
    loc = next((l for l in ev["localidades"] if l["codigo"] == codigo), None)
    if not loc:
        raise ReglaNegocioError("La localidad no existe.")
    if nuevo_precio_c < loc["precio_min_c"]:
        raise ReglaNegocioError(f"El precio no puede ser menor al mínimo del organizador ({formato_dinero(loc['precio_min_c'])}).")
    get_db().eventos.update_one({"_id": ev["_id"], "localidades.codigo": codigo},
                                {"$set": {"localidades.$.precio_c": int(nuevo_precio_c)}})
    return registrar("AJUSTE_PRECIO", nuevo_precio_c, usuario, evento_id=ev["_id"], localidad=codigo, fecha=fecha,
                     descripcion=f"{loc['nombre']} de {ev['nombre']}: {formato_dinero(loc['precio_c'])} → "
                                 f"{formato_dinero(nuevo_precio_c)}. {motivo}".strip(),
                     extra={"precio_anterior_c": loc["precio_c"]})


# ---- Lectura -----------------------------------------------------------------

def resumir(ev, momento=None):
    """Agrega datos calculados: estado visible, aforo, ocupación y precio desde."""
    momento = momento or ahora()
    locs = ev.get("localidades", [])
    ev["aforo_total"] = sum(l["aforo"] for l in locs)
    ev["vendidas_total"] = sum(l["vendidas"] for l in locs)
    ev["disponibles_total"] = sum(l["disponibles"] for l in locs)
    ev["ocupacion"] = round(ev["vendidas_total"] / ev["aforo_total"] * 100, 1) if ev["aforo_total"] else 0
    ev["desde_c"] = min((l["precio_c"] for l in locs), default=0)
    estado = ev["estado"]
    if estado == "publicado" and ev["fecha"] < momento:
        estado = "finalizado"
    elif estado == "publicado" and locs and ev["disponibles_total"] == 0:
        estado = "agotado"
    ev["estado_visible"] = estado
    cierre = ev["fecha"] - timedelta(hours=settings.REGLAS["cierre_venta_horas"])
    ev["venta_abierta"] = ev["estado"] == "publicado" and momento < cierre and ev["disponibles_total"] > 0
    ev["dias_restantes"] = max((ev["fecha"] - momento).days, 0)
    for l in locs:
        l["ocupacion"] = round(l["vendidas"] / l["aforo"] * 100, 1) if l["aforo"] else 0
    return ev


def listar(estado="", categoria="", texto=""):
    filtro = {}
    if categoria:
        filtro["categoria"] = categoria
    if texto:
        patron = {"$regex": re.escape(texto.strip()), "$options": "i"}
        filtro["$or"] = [{"nombre": patron}, {"recinto": patron}, {"organizador": patron}, {"codigo": patron}]
    eventos = [resumir(e) for e in get_db().eventos.find(filtro).sort("fecha", 1)]
    if estado:
        eventos = [e for e in eventos if e["estado_visible"] == estado]
    return eventos
