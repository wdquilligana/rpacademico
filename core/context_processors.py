from datetime import date

from django.conf import settings

MENU_ADMIN = [
    ("Gerencia", [
        ("panel", "Panel gerencial", "ti-layout-dashboard", "/panel/"),
        ("precios", "Estrategia de precios", "ti-scale", "/panel/precios/"),
    ]),
    ("Operación", [
        ("eventos", "Eventos y aforos", "ti-calendar-event", "/eventos/"),
        ("taquilla", "Vender en taquilla", "ti-ticket", "/ventas/nueva/"),
        ("ventas", "Ventas y pagos", "ti-receipt-2", "/ventas/"),
        ("transferencias", "Transferencias", "ti-building-bank", "/ventas/transferencias/"),
        ("acceso", "Control de acceso", "ti-scan", "/ventas/acceso/"),
    ]),
    ("Personas", [
        ("organizadores", "Organizadores", "ti-building-community", "/organizadores/"),
        ("clientes", "Clientes", "ti-users", "/clientes/"),
        ("solicitudes", "Atención al cliente", "ti-headset", "/clientes/solicitudes/"),
    ]),
    ("Auditoría", [
        ("transacciones", "Libro de transacciones", "ti-list-details", "/ventas/transacciones/"),
        ("correos", "Correos enviados", "ti-mail", "/ventas/correos/"),
    ]),
]

MENU_ORGANIZADOR = [
    ("Mi portal", [
        ("portal", "Mis eventos", "ti-calendar-star", "/organizador/"),
        ("portal_acceso", "Control de acceso", "ti-scan", "/organizador/acceso/"),
    ]),
]


def _activo(path):
    reglas = [("/panel/precios", "precios"), ("/panel", "panel"), ("/eventos", "eventos"), ("/ventas/nueva", "taquilla"),
              ("/ventas/acceso", "acceso"), ("/ventas/transacciones", "transacciones"),
              ("/ventas/transferencias", "transferencias"), ("/ventas/correos", "correos"), ("/ventas", "ventas"),
              ("/clientes/solicitudes", "solicitudes"), ("/clientes", "clientes"), ("/organizadores", "organizadores"),
              ("/organizador/acceso", "portal_acceso"), ("/organizador/", "portal")]
    for prefijo, clave in reglas:
        if path.startswith(prefijo):
            return clave
    return ""


def erp(request):
    usuario = getattr(request, "usuario", None)
    badges = {}
    if usuario and usuario.get("rol") == "admin":
        from core.db import get_db

        badges["transferencias"] = get_db().ventas.count_documents({"estado": "pendiente"})
    return {
        "badges": badges,
        "correo_real": "smtp" in settings.EMAIL_BACKEND,
        "menu": MENU_ORGANIZADOR if usuario and usuario.get("rol") == "organizador" else MENU_ADMIN,
        "menu_activo": _activo(request.path),
        "usuario": usuario,
        "hoy": date.today(),
        "empresa": "TicketDrams S.A.",
        "producto": "TicketDrams",
        "reglas": settings.REGLAS,
        "pago_transferencia": settings.PAGO_TRANSFERENCIA,
        "db_motor": "Modo prueba (memoria)" if settings.MONGO_URI.startswith("mongomock") else "MongoDB conectado",
    }
