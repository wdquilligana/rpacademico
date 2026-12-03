"""Imágenes (afiches de eventos) guardadas dentro de MongoDB, en la colección `imagenes`."""
from bson import Binary
from django.http import Http404, HttpResponse

from .db import get_db
from .utils import ReglaNegocioError, ahora, oid

TIPOS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_BYTES = 4 * 1024 * 1024


def guardar_imagen(contenido, mime, nombre="", usuario=""):
    if mime not in TIPOS:
        raise ReglaNegocioError("El afiche debe ser una imagen JPG, PNG o WEBP.")
    if len(contenido) > MAX_BYTES:
        raise ReglaNegocioError("El afiche no puede pesar más de 4 MB.")
    return get_db().imagenes.insert_one({"contenido": Binary(contenido), "mime": mime, "nombre": nombre,
                                         "bytes": len(contenido), "fecha": ahora(), "usuario": usuario}).inserted_id


def servir(request, imagen_id):
    img = get_db().imagenes.find_one({"_id": oid(imagen_id)})
    if not img:
        raise Http404
    resp = HttpResponse(bytes(img["contenido"]), content_type=img["mime"])
    resp["Cache-Control"] = "public, max-age=86400"
    return resp
