from django import template
from django.utils.safestring import mark_safe

from core.utils import fecha_larga, formato_dinero, nombre_mes

register = template.Library()


@register.filter(name="id")
def doc_id(doc):
    """Los documentos de MongoDB usan _id, que las plantillas no pueden leer."""
    try:
        return str(doc["_id"])
    except (KeyError, TypeError):
        return ""


@register.filter
def dinero(centavos):
    return formato_dinero(centavos)


@register.filter
def mes(fecha):
    return nombre_mes(fecha)


@register.filter
def larga(fecha):
    return fecha_larga(fecha) if fecha else ""


@register.filter
def pct(valor, decimales=1):
    try:
        return f"{float(valor):.{int(decimales)}f}%"
    except (TypeError, ValueError):
        return "—"


@register.filter
def num(valor, decimales=0):
    try:
        return f"{float(valor):,.{int(decimales)}f}"
    except (TypeError, ValueError):
        return "—"


@register.filter
def menos(a, b):
    return (a or 0) - (b or 0)


@register.filter
def por_ciento(parte, total):
    try:
        return round(float(parte) / float(total) * 100, 1) if total else 0
    except (TypeError, ValueError):
        return 0


@register.filter
def get(dic, clave):
    try:
        return dic.get(clave)
    except AttributeError:
        return None


@register.filter
def primero(texto):
    partes = (texto or "").split()
    return partes[0] if partes else ""


@register.filter
def iniciales(nombre):
    partes = [p for p in (nombre or "").split() if p]
    return "".join(p[0] for p in partes[:2]).upper() or "?"


@register.filter
def qr(texto, escala=4):
    """Código QR en SVG con la librería segno (incluida en la carpeta del proyecto)."""
    try:
        import segno
    except ImportError:  # respaldo: se muestra el código en texto
        return mark_safe(f'<div style="padding:30px 10px;font-family:monospace;font-weight:700">{texto}</div>')
    return mark_safe(segno.make(str(texto), error="m").svg_inline(scale=int(escala), dark="#160F2E", border=2))


CATEGORIAS = {
    "Concierto": ("ti-microphone-2", "cat-concierto"),
    "Deporte": ("ti-ball-football", "cat-deporte"),
    "Teatro": ("ti-masks-theater", "cat-teatro"),
    "Festival": ("ti-confetti", "cat-festival"),
    "Stand-up": ("ti-mood-happy", "cat-standup"),
    "Cultural": ("ti-palette", "cat-cultural"),
}


@register.filter
def cat_icono(cat):
    return CATEGORIAS.get(cat, ("ti-ticket", ""))[0]


@register.filter
def cat_clase(cat):
    return CATEGORIAS.get(cat, ("", "cat-cultural"))[1]


MODULOS = {"ventas": "Ventas y pagos", "clientes": "Clientes y atención", "eventos": "Eventos e inventario"}


@register.filter
def modulo(clave):
    return MODULOS.get(clave, clave)


ESTADOS = {
    "borrador": ("Borrador", "neutral"),
    "publicado": ("En venta", "success"),
    "agotado": ("Agotado", "accent"),
    "finalizado": ("Finalizado", "neutral"),
    "cancelado": ("Cancelado", "danger"),
    "pagada": ("Pagada", "success"),
    "pendiente": ("Verificando pago", "warning"),
    "rechazada": ("Rechazada", "danger"),
    "reembolsada": ("Reembolsada", "warning"),
    "valido": ("Válido", "success"),
    "usado": ("Usado", "info"),
    "anulado": ("Anulado", "danger"),
    "aplicada": ("Aplicada", "success"),
    "abierta": ("Abierta", "warning"),
    "en_proceso": ("En proceso", "info"),
    "resuelta": ("Resuelta", "success"),
    "activo": ("Activo", "success"),
    "alta": ("Alta", "danger"),
    "media": ("Media", "warning"),
    "baja": ("Baja", "neutral"),
}


@register.inclusion_tag("partials/badge.html")
def estado(valor):
    texto, tono = ESTADOS.get(valor, (str(valor).replace("_", " ").capitalize(), "neutral"))
    return {"texto": texto, "tono": tono}
