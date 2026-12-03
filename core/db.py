"""Conexión única a MongoDB.

MONGO_URI=mongodb://...      -> servidor MongoDB real (local o Atlas)
MONGO_URI=mongomock://       -> base en memoria, solo para pruebas automáticas
"""
import os

from django.conf import settings
from pymongo import ASCENDING, DESCENDING

_client = None
_db = None


def get_db():
    global _client, _db
    if _db is None:
        uri = settings.MONGO_URI
        if uri.startswith("mongomock://"):
            import mongomock

            _client = mongomock.MongoClient()
        else:
            from pymongo import MongoClient

            _client = MongoClient(uri, serverSelectionTimeoutMS=4000, tz_aware=False)
        _db = _client[settings.MONGO_DB_NAME]
        ensure_indexes(_db)
        if uri.startswith("mongomock://") and os.environ.get("AUTO_SEED") == "1":
            # Modo demostración en memoria (sin servidor): carga datos al arrancar.
            from django.core.management import call_command

            call_command("seed")
    return _db


def reset_db_for_tests():
    """Usado por las pruebas: descarta la conexión actual."""
    global _client, _db
    _client = None
    _db = None


def ensure_indexes(db):
    db.usuarios.create_index("username", unique=True)
    db.eventos.create_index("codigo", unique=True)
    db.eventos.create_index([("estado", ASCENDING), ("fecha", ASCENDING)])
    db.clientes.create_index("cedula", unique=True)
    db.clientes.create_index("codigo", unique=True)
    db.ventas.create_index("codigo", unique=True)
    db.ventas.create_index("token", unique=True)
    db.ventas.create_index([("evento_id", ASCENDING), ("estado", ASCENDING)])
    db.ventas.create_index("cliente_id")
    db.tickets.create_index("codigo", unique=True)
    db.tickets.create_index("venta_id")
    db.tickets.create_index([("evento_id", ASCENDING), ("estado", ASCENDING)])
    db.transacciones.create_index("codigo", unique=True)
    db.transacciones.create_index([("fecha", DESCENDING)])
    db.solicitudes.create_index("codigo", unique=True)
    db.bloqueos.create_index([("evento_id", ASCENDING), ("localidad", ASCENDING), ("asiento", ASCENDING)], unique=True)
    db.bloqueos.create_index("token")


def siguiente_codigo(prefijo, ancho=6):
    """Genera códigos legibles y únicos: EVT-0001, V-000001, TX-0000001."""
    db = get_db()
    doc = db.contadores.find_one_and_update(
        {"_id": prefijo},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=True,
    )
    return f"{prefijo}-{doc['seq']:0{ancho}d}"
