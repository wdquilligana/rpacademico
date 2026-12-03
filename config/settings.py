"""Configuración de TicketDrams ERP.

Toda la información del negocio (usuarios, eventos, clientes, ventas, tickets,
transacciones, solicitudes y decisiones) se guarda en MongoDB mediante PyMongo
(ver core/db.py). Django no usa base relacional: la sesión y los mensajes
viajan en cookies firmadas.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _cargar_env():
    ruta = BASE_DIR / ".env"
    if ruta.exists():
        for linea in ruta.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                clave, valor = linea.split("=", 1)
                os.environ.setdefault(clave.strip(), valor.strip())


_cargar_env()

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-ticketdrams-cambie-esta-clave-en-produccion-41c7e")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",")

# --- MongoDB -----------------------------------------------------------------
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME = os.environ.get("MONGO_DB_NAME", "ticketdrams")

INSTALLED_APPS = [
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
    "eventos",
    "ventas",
    "clientes",
    "gerencia",
    "organizadores",
    "tienda",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.auth.LoginRequiredMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.erp",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Sin base relacional: todo el negocio vive en MongoDB.
DATABASES = {}
SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 60 * 60 * 8
MESSAGE_STORAGE = "django.contrib.messages.storage.cookie.CookieStorage"

LANGUAGE_CODE = "es-ec"
TIME_ZONE = "America/Guayaquil"
USE_I18N = True
USE_TZ = False

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Reglas del negocio de TicketDrams
REGLAS = {
    "cargo_servicio_pct": 8,          # comisión de TicketDrams sobre cada venta
    "max_entradas_compra": 6,         # por transacción
    "max_entradas_cliente": 6,        # por persona y evento, sumando todas sus compras (evita la reventa)
    "cierre_venta_horas": 2,          # la venta se cierra 2 h antes del evento
    "devolucion_horas_compra": 24,    # solo se acepta devolución dentro de las 24 h siguientes a la compra
    "transferencia_horas": 24,        # plazo para verificar una transferencia; luego la reserva se libera
    "checkin_ventana_horas": 6,       # el control de acceso abre 6 h antes
    "meta_ocupacion_pct": 70,
    "meta_ventas_mensual": 25000,
}

# Datos que ve el cliente cuando paga por transferencia (los campos vacíos no se muestran)
PAGO_TRANSFERENCIA = {
    "banco": os.environ.get("TRANSFERENCIA_BANCO", "Banco Pichincha"),
    "tipo_cuenta": os.environ.get("TRANSFERENCIA_TIPO", "Ahorros"),
    "numero": os.environ.get("TRANSFERENCIA_CUENTA", "2210468214"),
    "titular": os.environ.get("TRANSFERENCIA_TITULAR", "Williams David Quilligana Guzmán"),
    "cedula": os.environ.get("TRANSFERENCIA_CEDULA", "0803624022"),
    "concepto": "TICKETDRAMS",
}

# --- Correo electrónico ---------------------------------------------------------
# Sin configuración, los correos se muestran en la terminal (modo desarrollo) y
# quedan guardados en MongoDB (colección `correos`) para verlos en el ERP.
# Para enviarlos de verdad con Gmail, define en .env EMAIL_HOST_USER y
# EMAIL_HOST_PASSWORD (contraseña de aplicación de Google).
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
if EMAIL_HOST_USER and EMAIL_HOST_PASSWORD:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = os.environ.get("EMAIL_HOST", "smtp.gmail.com")
    EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
    EMAIL_USE_TLS = True
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", f"TicketDrams <{EMAIL_HOST_USER or 'no-responder@ticketdrams.ec'}>")
SITIO_URL = os.environ.get("SITIO_URL", "http://127.0.0.1:8000")
