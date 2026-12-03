"""Envío de correos a los clientes.

Cada correo se envía con el backend de Django (SMTP de Gmail si está
configurado, o la terminal en desarrollo) y además se guarda en la colección
`correos` de MongoDB, para poder revisarlo en el ERP (Auditoría → Correos).
Los QR de los tickets viajan como imágenes PNG incrustadas (cid:), que Gmail
y Outlook sí muestran.
"""
import base64
import io
import logging
from email.mime.image import MIMEImage

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags

from .db import get_db
from .utils import ahora

log = logging.getLogger(__name__)
SILENCIAR = False  # la carga de datos de prueba no envía correos
# Direcciones inventadas de los datos de prueba: se registran pero nunca salen a internet
DOMINIOS_DEMO = ("@correo.ec", "@ticketdrams.ec", "@productora.ec")


def _qr_png(texto):
    import segno

    buf = io.BytesIO()
    segno.make(texto, error="m").save(buf, kind="png", scale=6, border=2, dark="#160F2E")
    return buf.getvalue()


def enviar(para, asunto, plantilla, contexto, tipo, refs=None, qrs=()):
    """Envía un correo HTML. `qrs` = códigos de ticket que se incrustan como QR."""
    if SILENCIAR or not para:
        return None
    contexto = {**contexto, "sitio": settings.SITIO_URL, "asunto": asunto}
    imagenes = {c: _qr_png(c) for c in qrs}
    html = render_to_string(plantilla, {**contexto, "qr": {c: f"cid:qr-{c}" for c in imagenes}})
    vista = render_to_string(plantilla, {**contexto, "qr": {
        c: "data:image/png;base64," + base64.b64encode(png).decode() for c, png in imagenes.items()}})
    texto = strip_tags(html).replace("\n\n\n", "\n")
    registro = {"para": para, "asunto": asunto, "tipo": tipo, "fecha": ahora(), "html": str(vista),
                "backend": settings.EMAIL_BACKEND.rsplit(".", 2)[-2], **(refs or {})}
    if para.lower().endswith(DOMINIOS_DEMO):
        registro.update({"estado": "enviado", "backend": "demo (no sale a internet)"})
        get_db().correos.insert_one(registro)
        return registro
    try:
        msg = EmailMultiAlternatives(asunto, texto, settings.DEFAULT_FROM_EMAIL, [para])
        msg.attach_alternative(html, "text/html")
        if imagenes:
            msg.mixed_subtype = "related"
            for codigo, png in imagenes.items():
                img = MIMEImage(png, "png")
                img.add_header("Content-ID", f"<qr-{codigo}>")
                img.add_header("Content-Disposition", "inline", filename=f"{codigo}.png")
                msg.attach(img)
        msg.send()
        registro["estado"] = "enviado"
    except Exception as exc:  # el correo nunca debe romper una venta
        log.warning("No se pudo enviar el correo a %s: %s", para, exc)
        registro.update({"estado": "fallido", "error": str(exc)})
    get_db().correos.insert_one(registro)
    return registro


# ---- Correos del negocio ------------------------------------------------------------

def _datos_venta(venta):
    db = get_db()
    evento = db.eventos.find_one({"_id": venta["evento_id"]})
    cliente = db.clientes.find_one({"_id": venta["cliente_id"]})
    tickets = list(db.tickets.find({"venta_id": venta["_id"]}))
    return evento, cliente, tickets


def tickets_emitidos(venta):
    evento, cliente, tickets = _datos_venta(venta)
    return enviar(cliente["email"], f"Tus entradas para {evento['nombre']} · {venta['codigo']}", "correos/tickets.html",
                  {"venta": venta, "evento": evento, "cliente": cliente, "tickets": tickets}, "tickets",
                  {"venta_id": venta["_id"], "cliente_id": cliente["_id"]}, qrs=[t["codigo"] for t in tickets])


def transferencia_pendiente(venta):
    evento, cliente, _ = _datos_venta(venta)
    return enviar(cliente["email"], f"Recibimos tu reserva {venta['codigo']}: estamos verificando tu transferencia",
                  "correos/transferencia_pendiente.html",
                  {"venta": venta, "evento": evento, "cliente": cliente, "cuenta": settings.PAGO_TRANSFERENCIA,
                   "horas": settings.REGLAS["transferencia_horas"]}, "transferencia_pendiente",
                  {"venta_id": venta["_id"], "cliente_id": cliente["_id"]})


def transferencia_rechazada(venta, motivo):
    evento, cliente, _ = _datos_venta(venta)
    return enviar(cliente["email"], f"No pudimos verificar tu transferencia · {venta['codigo']}", "correos/aviso.html",
                  {"cliente": cliente, "titulo": "No pudimos verificar tu transferencia",
                   "mensaje": f"Tu reserva {venta['codigo']} para {evento['nombre']} fue anulada. Motivo: {motivo}. "
                              "Las entradas volvieron a la venta. Si ya transferiste, responde este correo con tu comprobante.",
                   "boton": ("Volver a comprar", f"/evento/{evento['codigo']}/")}, "transferencia_rechazada",
                  {"venta_id": venta["_id"], "cliente_id": cliente["_id"]})


def reembolso_aprobado(venta, transaccion):
    evento, cliente, _ = _datos_venta(venta)
    return enviar(cliente["email"], f"Devolución aprobada · {venta['codigo']}", "correos/aviso.html",
                  {"cliente": cliente, "titulo": "Tu devolución fue aprobada",
                   "mensaje": f"Anulamos tus entradas de la compra {venta['codigo']} para {evento['nombre']} y devolveremos "
                              f"{venta['total_c'] / 100:,.2f} USD a tu medio de pago en 3 a 5 días hábiles (transacción {transaccion}).",
                   "boton": ("Ver mis entradas", "/mis-entradas/")}, "reembolso",
                  {"venta_id": venta["_id"], "cliente_id": cliente["_id"]})


def bienvenida(cliente):
    return enviar(cliente["email"], "¡Bienvenido a TicketDrams!", "correos/aviso.html",
                  {"cliente": cliente, "titulo": f"¡Hola, {cliente['nombres'].split()[0]}! Tu cuenta está lista",
                   "mensaje": "Ya puedes comprar entradas para conciertos, teatro, deportes y festivales en todo Ecuador. "
                              "Tus tickets con código QR siempre estarán en Mis entradas.",
                   "boton": ("Ver la cartelera", "/")}, "bienvenida", {"cliente_id": cliente["_id"]})


def recuperar_contrasena(cliente, enlace):
    return enviar(cliente["email"], "Restablece tu contraseña de TicketDrams", "correos/aviso.html",
                  {"cliente": cliente, "titulo": "Restablece tu contraseña",
                   "mensaje": "Recibimos una solicitud para cambiar la contraseña de tu cuenta. El enlace vence en 1 hora. "
                              "Si no fuiste tú, ignora este correo: tu contraseña no cambiará.",
                   "boton": ("Crear nueva contraseña", enlace)}, "recuperacion", {"cliente_id": cliente["_id"]})


def respuesta_solicitud(solicitud, texto):
    cliente = get_db().clientes.find_one({"_id": solicitud["cliente_id"]})
    return enviar(cliente["email"], f"Respuesta a tu solicitud {solicitud['codigo']}", "correos/aviso.html",
                  {"cliente": cliente, "titulo": f"Respondimos tu solicitud: {solicitud['asunto']}", "mensaje": texto,
                   "boton": ("Ir a mi cuenta", "/mis-entradas/")}, "solicitud",
                  {"cliente_id": cliente["_id"], "solicitud_id": solicitud["_id"]})
