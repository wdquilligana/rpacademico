"""Asientos numerados por localidad y bloqueo temporal mientras el cliente paga.

Cada localidad tiene sus asientos numerados del 1 al aforo, organizados en filas
(A, B, C…). Los asientos vendidos se guardan en `eventos.localidades[].ocupados`
(se agregan y quitan con una sola operación atómica junto con el inventario).
Mientras el cliente paga, los asientos que eligió quedan bloqueados 10 minutos
en la colección `bloqueos` (un documento por asiento con índice único): dos
personas no pueden apartar el mismo asiento al mismo tiempo.
"""
import math
from datetime import timedelta

from pymongo.errors import BulkWriteError, DuplicateKeyError

from core.db import get_db
from core.utils import ReglaNegocioError, ahora

MINUTOS_BLOQUEO = 10


def columnas(aforo):
    return max(8, min(30, math.ceil(math.sqrt(aforo * 2.2))))


def fila(n):
    """0 → A, 25 → Z, 26 → AA…"""
    letras = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        letras = chr(65 + r) + letras
    return letras


def etiqueta(numero, aforo):
    c = columnas(aforo)
    return f"Fila {fila((numero - 1) // c)} · Asiento {(numero - 1) % c + 1}"


def _limpiar():
    get_db().bloqueos.delete_many({"expira": {"$lt": ahora()}})


def bloqueados(evento_id, codigo, excepto_token=None):
    _limpiar()
    f = {"evento_id": evento_id, "localidad": codigo}
    if excepto_token:
        f["token"] = {"$ne": excepto_token}
    return [b["asiento"] for b in get_db().bloqueos.find(f, {"asiento": 1})]


def plano(evento, token=None):
    """Datos para dibujar los asientos de cada localidad en la tienda."""
    out = {}
    for l in evento["localidades"]:
        out[l["codigo"]] = {"nombre": l["nombre"], "precio": l["precio_c"] / 100, "aforo": l["aforo"],
                            "cols": columnas(l["aforo"]), "ocupados": sorted(l.get("ocupados", [])),
                            "bloqueados": bloqueados(evento["_id"], l["codigo"], token)}
    return out


def liberar_bloqueo(token):
    if token:
        get_db().bloqueos.delete_many({"token": token})


def bloquear(evento, seleccion, token):
    """Aparta los asientos elegidos por 10 minutos. `seleccion` = {localidad: [números]}."""
    db = get_db()
    _limpiar()
    liberar_bloqueo(token)
    expira = ahora() + timedelta(minutes=MINUTOS_BLOQUEO)
    docs = []
    for codigo, numeros in seleccion.items():
        loc = next((l for l in evento["localidades"] if l["codigo"] == codigo), None)
        if not loc:
            raise ReglaNegocioError("La localidad seleccionada no existe.")
        ocupados = set(loc.get("ocupados", []))
        for n in numeros:
            if not 1 <= n <= loc["aforo"]:
                raise ReglaNegocioError("Uno de los asientos elegidos no existe.")
            if n in ocupados:
                raise ReglaNegocioError(f"El asiento {etiqueta(n, loc['aforo'])} de {loc['nombre']} ya fue vendido. Elige otro.")
            docs.append({"evento_id": evento["_id"], "localidad": codigo, "asiento": n, "token": token, "expira": expira})
    if not docs:
        return expira
    try:
        db.bloqueos.insert_many(docs, ordered=True)
    except (BulkWriteError, DuplicateKeyError):
        liberar_bloqueo(token)
        raise ReglaNegocioError("Alguien acaba de apartar uno de esos asientos. Elige otros, por favor.")
    return expira


def asignar(evento, codigo, cantidad, pedidos=None):
    """Devuelve los números de asiento para una línea de venta: los elegidos o los mejores libres."""
    loc = next(l for l in evento["localidades"] if l["codigo"] == codigo)
    if pedidos:
        pedidos = [int(n) for n in pedidos][:cantidad]
        if len(pedidos) == cantidad:
            return pedidos
    ocupados = set(loc.get("ocupados", [])) | set(bloqueados(evento["_id"], codigo))
    libres = [n for n in range(1, loc["aforo"] + 1) if n not in ocupados]
    # se prefieren asientos juntos, lo más adelante posible
    for i in range(len(libres) - cantidad + 1):
        tramo = libres[i:i + cantidad]
        if tramo[-1] - tramo[0] == cantidad - 1:
            return tramo
    return libres[:cantidad]


def tipo_recinto(recinto):
    """Qué plano dibujar según el lugar del evento."""
    r = (recinto or "").lower()
    if "estadio" in r:
        return "estadio"
    if "toros" in r:
        return "toros"
    if "coliseo" in r:
        return "coliseo"
    if any(k in r for k in ("teatro", "casa de la música", "ágora", "agora", "auditorio")):
        return "teatro"
    return "escenario"
