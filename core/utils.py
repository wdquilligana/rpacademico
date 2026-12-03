"""Utilidades compartidas: dinero en centavos, fechas y validaciones."""
import secrets
import string
import calendar
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from bson import ObjectId
from bson.errors import InvalidId


class ReglaNegocioError(Exception):
    """Se lanza cuando una operación incumple una regla del negocio.

    El mensaje está pensado para mostrarse al usuario tal cual.
    """

    def __init__(self, mensaje, regla=None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.regla = regla


# ---- Dinero ----------------------------------------------------------------
# Todo el dinero se guarda en centavos (enteros) para evitar errores de redondeo.

def a_centavos(valor):
    if valor is None or valor == "":
        return 0
    try:
        d = Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ReglaNegocioError("El monto ingresado no es válido.") from exc
    return int(d * 100)


def a_dolares(centavos):
    return (Decimal(int(centavos or 0)) / Decimal(100)).quantize(Decimal("0.01"))


def formato_dinero(centavos):
    valor = a_dolares(centavos)
    signo = "-" if valor < 0 else ""
    return f"{signo}${abs(valor):,.2f}"


# ---- Fechas ----------------------------------------------------------------

def ahora():
    return datetime.now().replace(microsecond=0)


def sumar_meses(fecha, meses):
    mes = fecha.month - 1 + meses
    anio = fecha.year + mes // 12
    mes = mes % 12 + 1
    dia = min(fecha.day, calendar.monthrange(anio, mes)[1])
    return fecha.replace(year=anio, month=mes, day=dia)


def inicio_mes(fecha):
    return datetime(fecha.year, fecha.month, 1)


def fin_mes(fecha):
    ultimo = calendar.monthrange(fecha.year, fecha.month)[1]
    return datetime(fecha.year, fecha.month, ultimo, 23, 59, 59)


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MESES_CORTOS = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]


def nombre_mes(fecha, corto=False):
    if corto:
        return f"{MESES_CORTOS[fecha.month - 1]} {str(fecha.year)[2:]}"
    return f"{MESES[fecha.month - 1]} {fecha.year}"


# ---- Identificadores -------------------------------------------------------

def oid(valor):
    if isinstance(valor, ObjectId):
        return valor
    try:
        return ObjectId(str(valor))
    except (InvalidId, TypeError):
        return None


def codigo_aleatorio(bloques=2, largo=4):
    """Código difícil de adivinar para tickets: TD-7KQ2-M9XA."""
    alfabeto = "".join(c for c in string.ascii_uppercase + string.digits if c not in "O0I1")
    return "-".join("".join(secrets.choice(alfabeto) for _ in range(largo)) for _ in range(bloques))


# ---- Validaciones ----------------------------------------------------------

def cedula_valida(cedula):
    """Valida una cédula ecuatoriana con el algoritmo de módulo 10."""
    if not cedula or len(cedula) != 10 or not cedula.isdigit():
        return False
    provincia = int(cedula[:2])
    if not (1 <= provincia <= 24 or provincia == 30):
        return False
    if int(cedula[2]) >= 6:
        return False
    total = 0
    for i, digito in enumerate(cedula[:9]):
        producto = int(digito) * (2 if i % 2 == 0 else 1)
        total += producto - 9 if producto > 9 else producto
    verificador = (10 - total % 10) % 10
    return verificador == int(cedula[9])


def edad(fecha_nacimiento, hoy=None):
    hoy = hoy or date.today()
    if isinstance(fecha_nacimiento, datetime):
        fecha_nacimiento = fecha_nacimiento.date()
    return hoy.year - fecha_nacimiento.year - (
        (hoy.month, hoy.day) < (fecha_nacimiento.month, fecha_nacimiento.day)
    )


def tarjeta_valida(numero):
    """Algoritmo de Luhn: valida el número de una tarjeta de crédito o débito."""
    digitos = [int(d) for d in str(numero) if d.isdigit()]
    if len(digitos) < 13 or len(digitos) > 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digitos)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def fecha_larga(fecha):
    return f"{DIAS[fecha.weekday()]} {fecha.day} de {MESES[fecha.month - 1]} de {fecha.year}"
