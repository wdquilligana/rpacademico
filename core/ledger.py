"""Libro de transacciones (TPS).

Cada operación que mueve dinero o inventario deja un registro en la colección
`transacciones` con su código, el módulo que la originó y las referencias
(evento, localidad, venta, cliente) que permiten rastrear el cambio hasta su
origen. Los intentos rechazados también se registran como evidencia.
"""
from .db import get_db, siguiente_codigo
from .utils import ahora

TIPOS = {
    "VENTA": ("Venta de entradas", "ventas"),
    "RESERVA": ("Reserva por transferencia", "ventas"),
    "REEMBOLSO": ("Reembolso", "clientes"),
    "AJUSTE_PRECIO": ("Ajuste de precio", "eventos"),
    "CHECKIN": ("Ingreso al evento", "ventas"),
}


def registrar(tipo, monto_c, usuario, *, evento_id=None, localidad=None, venta_id=None, cliente_id=None,
              cantidad=None, descripcion="", estado="aplicada", error=None, canal=None, fecha=None, extra=None):
    etiqueta, modulo = TIPOS[tipo]
    doc = {
        "codigo": siguiente_codigo("TX", 7),
        "tipo": tipo,
        "tipo_nombre": etiqueta,
        "modulo_origen": modulo,
        "fecha": fecha or ahora(),
        "usuario": usuario,
        "canal": canal,
        "evento_id": evento_id,
        "localidad": localidad,
        "venta_id": venta_id,
        "cliente_id": cliente_id,
        "cantidad": cantidad,
        "monto_c": int(monto_c or 0),
        "descripcion": descripcion,
        "estado": estado,
        "error": error,
        **(extra or {}),
    }
    doc["_id"] = get_db().transacciones.insert_one(doc).inserted_id
    return doc


def registrar_rechazo(tipo, monto_c, usuario, error, **refs):
    return registrar(tipo, monto_c, usuario, estado="rechazada", error=error, **refs)
