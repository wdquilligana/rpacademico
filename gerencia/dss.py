"""DSS: ¿Qué estrategia de precio conviene aplicar a una localidad de un evento?

Decisión: elegir entre mantener el precio, hacer una promoción, subirlo o
vender por etapas, para lo que queda de la venta.
Datos del ERP: precio actual y mínimo del organizador, aforo, entradas vendidas
y disponibles, ritmo de venta de los últimos 14 días y días que faltan.
Modelo: demanda esperada = ritmo diario × días restantes × (1 + ajuste de demanda);
        al cambiar el precio en Δ, la demanda cambia en (1 + Δ)^(−elasticidad).
Restricciones: no vender más que el cupo disponible, no bajar del precio
mínimo del organizador y alcanzar la ocupación mínima al final del evento.
Criterio: entre las estrategias factibles, la de mayor ingreso adicional;
si empatan, la de mayor ocupación.
Supuestos que se pueden variar: elasticidad, ajuste de demanda y ocupación mínima.
"""
from datetime import timedelta

from django.conf import settings

from core.db import get_db
from core.utils import ahora, formato_dinero, oid
from eventos.services import resumir

ESTRATEGIAS = [
    ("mantener", "Mantener el precio", 0.0),
    ("promo10", "Promoción −10%", -0.10),
    ("promo20", "Promoción −20%", -0.20),
    ("alza10", "Subir precio +10%", 0.10),
    ("alza20", "Subir precio +20%", 0.20),
    ("etapas", "Precio por etapas (−10% y luego +15%)", None),
]


def _redondear(c):
    """Precios comerciales: múltiplos de $0.50."""
    return int(round(c / 50.0)) * 50


def ritmo_venta(evento, codigo, momento=None, dias=14):
    momento = momento or ahora()
    desde = momento - timedelta(days=dias)
    publicado = evento.get("fecha_publicacion") or evento.get("fecha_creacion") or desde
    dias_reales = max(1, min(dias, (momento - publicado).days or 1))
    n = get_db().tickets.count_documents({"evento_id": evento["_id"], "localidad": codigo,
                                          "estado": {"$in": ["valido", "usado"]}, "fecha_emision": {"$gte": desde}})
    return n / dias_reales, n, dias_reales


def evaluar(loc, base, elasticidad, ocup_min):
    p = loc["precio_c"]
    disp, vend, aforo = loc["disponibles"], loc["vendidas"], loc["aforo"]
    alts = []
    for clave, nombre, delta in ESTRATEGIAS:
        if delta is None:
            p1, p2 = _redondear(p * 0.90), _redondear(p * 1.15)
            q1 = min(disp // 2, round(base * 0.5 * (0.90 ** -elasticidad)))
            q2 = min(disp - q1, round(base * 0.5 * (1.15 ** -elasticidad)))
            q, ingreso, precio, precio_min = q1 + q2, q1 * p1 + q2 * p2, p1, p1
            detalle = f"{q1} a {formato_dinero(p1)} y {q2} a {formato_dinero(p2)}"
        else:
            precio = _redondear(p * (1 + delta))
            q = min(disp, round(base * ((1 + delta) ** -elasticidad)))
            ingreso, precio_min, detalle = q * precio, precio, f"{q} entradas a {formato_dinero(precio)}"
        ocup = (vend + q) / aforo * 100 if aforo else 0
        motivos = []
        if precio_min < loc["precio_min_c"]:
            motivos.append(f"Baja del mínimo del organizador ({formato_dinero(loc['precio_min_c'])})")
        if ocup < ocup_min:
            motivos.append(f"Ocupación final {ocup:.0f}% < {ocup_min:g}%")
        alts.append({"clave": clave, "nombre": nombre, "precio_c": precio, "vendidas_extra": q,
                     "ingreso_c": int(ingreso), "ocupacion": round(ocup, 1), "detalle": detalle,
                     "factible": not motivos, "motivos": motivos, "sobrante": disp - q})
    factibles = [a for a in alts if a["factible"]]
    if factibles:
        rec = max(factibles, key=lambda a: (a["ingreso_c"], a["ocupacion"]))
        rec["recomendada"] = True
    else:
        rec = None
    return alts, rec


def analizar(evento_id, codigo, elasticidad=1.4, ajuste=0.0, ocup_min=None):
    db = get_db()
    ocup_min = ocup_min if ocup_min is not None else settings.REGLAS["meta_ocupacion_pct"]
    ev = db.eventos.find_one({"_id": oid(evento_id)})
    if not ev:
        return None
    resumir(ev)
    loc = next((l for l in ev["localidades"] if l["codigo"] == codigo), None) or (ev["localidades"] or [None])[0]
    if not loc:
        return None
    ritmo, recientes, dias_ritmo = ritmo_venta(ev, loc["codigo"])
    dias = max((ev["fecha"] - ahora()).total_seconds() / 86400, 0)

    def base_para(aj):
        return ritmo * dias * (1 + aj / 100)

    alts, rec = evaluar(loc, base_para(ajuste), elasticidad, ocup_min)

    def sens(valores, fn, etiqueta, actual):
        filas = []
        for v in valores:
            _, r = fn(v)
            filas.append({"supuesto": etiqueta(v), "actual": abs(v - actual) < 1e-9, "rec": r})
        return filas

    sensibilidades = [
        ("Si cambia la elasticidad", sens([0.6, 1.0, 1.4, 1.8, 2.2], lambda v: evaluar(loc, base_para(ajuste), v, ocup_min),
                                          lambda v: f"{v:.1f}", elasticidad)),
        ("Si cambia la demanda", sens([-30, -15, 0, 15, 30], lambda v: evaluar(loc, base_para(v), elasticidad, ocup_min),
                                      lambda v: f"{v:+d}%" if v else "Actual", ajuste)),
        ("Si cambia la ocupación mínima", sens([50, 60, 70, 80, 90], lambda v: evaluar(loc, base_para(ajuste), elasticidad, v),
                                               lambda v: f"{v}%", ocup_min)),
    ]
    base_rec = (rec or {}).get("nombre")
    cambios = []
    for titulo, filas in sensibilidades:
        for f in filas:
            nombre = (f["rec"] or {}).get("nombre")
            if not f["actual"] and nombre != base_rec:
                cambios.append(f"{titulo.lower().replace('si cambia la ', '')} {f['supuesto']}: {nombre or 'ninguna factible'}")

    explicacion = None
    if rec:
        mantener = next(a for a in alts if a["clave"] == "mantener")
        dif = rec["ingreso_c"] - mantener["ingreso_c"]
        explicacion = (
            f"Se recomienda «{rec['nombre']}» porque es la estrategia factible con mayor ingreso esperado: "
            f"{formato_dinero(rec['ingreso_c'])} por {rec['vendidas_extra']} entradas más"
            + (f", {formato_dinero(dif)} más que mantener el precio" if rec["clave"] != "mantener" and dif > 0 else "")
            + f". La localidad terminaría con {rec['ocupacion']:.0f}% de ocupación, sobre el mínimo de {ocup_min:g}%, "
              f"y el precio no baja del mínimo del organizador."
        )
    return {
        "evento": ev, "loc": loc, "ritmo": ritmo, "recientes": recientes, "dias_ritmo": dias_ritmo,
        "dias": dias, "demanda": base_para(ajuste), "elasticidad": elasticidad, "ajuste": ajuste,
        "ocup_min": ocup_min, "alternativas": alts, "recomendada": rec, "explicacion": explicacion,
        "sensibilidades": sensibilidades,
        "cambios": cambios,
        "grafico": {"labels": [a["nombre"] for a in alts], "ingreso": [a["ingreso_c"] / 100 for a in alts],
                    "ocupacion": [a["ocupacion"] for a in alts], "factible": [a["factible"] for a in alts],
                    "minimo": ocup_min},
    }
