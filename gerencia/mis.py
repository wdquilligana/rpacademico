"""MIS: indicadores gerenciales calculados con las transacciones del ERP.

Indicador 1 · Ocupación de eventos
    Fórmula: Σ entradas vendidas ÷ Σ aforo de los eventos del mes × 100
    Período: eventos cuya fecha cae en el mes seleccionado (publicados, agotados o finalizados)
    Pregunta: ¿Qué eventos necesitan más promoción para llenar su aforo?

Indicador 2 · Ventas netas del mes
    Fórmula: Σ total de las ventas pagadas del mes − Σ reembolsos del mes;
             cumplimiento = ventas netas ÷ meta mensual × 100
    Período: mes calendario (fecha de la transacción)
    Pregunta: ¿Estamos alcanzando la meta mensual de ventas y qué canal y categoría las impulsan?
"""
from collections import defaultdict
from datetime import datetime

from django.conf import settings

from core.db import get_db
from core.utils import ahora, fin_mes, inicio_mes, nombre_mes, sumar_meses
from eventos.services import resumir

FICHAS = {
    "ocupacion": {
        "nombre": "Ocupación de eventos",
        "formula": "Σ entradas vendidas ÷ Σ aforo de los eventos del mes × 100",
        "periodo": "Eventos cuya fecha está dentro del mes seleccionado",
        "pregunta": "¿Qué eventos necesitan más promoción para llenar su aforo?",
        "fuente": "Colección eventos: localidades[].vendidas y localidades[].aforo",
    },
    "ventas": {
        "nombre": "Ventas netas del mes",
        "formula": "Σ total de ventas pagadas del mes − Σ reembolsos del mes; cumplimiento = ventas ÷ meta × 100",
        "periodo": "Mes calendario, según la fecha de cada transacción",
        "pregunta": "¿Estamos alcanzando la meta mensual de ventas y qué canal y categoría las impulsan?",
        "fuente": "Colecciones ventas (estado pagada o reembolsada) y transacciones (tipo REEMBOLSO)",
    },
}

VALIDAS = ["publicado", "finalizado"]


def ocupacion(mes):
    desde, hasta = inicio_mes(mes), fin_mes(mes)
    eventos = [resumir(e) for e in get_db().eventos.find({"estado": {"$in": VALIDAS}, "fecha": {"$gte": desde, "$lte": hasta}})]
    aforo = sum(e["aforo_total"] for e in eventos)
    vendidas = sum(e["vendidas_total"] for e in eventos)
    return {"valor": vendidas / aforo * 100 if aforo else 0.0, "aforo": aforo, "vendidas": vendidas,
            "eventos": sorted(eventos, key=lambda e: e["ocupacion"])}


def ventas_netas(mes):
    db = get_db()
    desde, hasta = inicio_mes(mes), fin_mes(mes)
    ventas = list(db.ventas.find({"estado": {"$in": ["pagada", "reembolsada"]}, "fecha": {"$gte": desde, "$lte": hasta}}))
    reembolsos = list(db.transacciones.find({"tipo": "REEMBOLSO", "estado": "aplicada", "fecha": {"$gte": desde, "$lte": hasta}}))
    bruto = sum(v["total_c"] for v in ventas)
    reemb = -sum(t["monto_c"] for t in reembolsos)
    return {"valor_c": bruto - reemb, "bruto_c": bruto, "reembolsos_c": reemb, "ventas": ventas,
            "numero": len(ventas), "entradas": sum(v["cantidad"] for v in ventas),
            "cargo_c": sum(v["cargo_c"] for v in ventas if v["estado"] == "pagada")}


def panel(mes):
    db = get_db()
    reglas = settings.REGLAS
    mes = inicio_mes(mes)
    ant = sumar_meses(mes, -1)
    oc, oc_ant = ocupacion(mes), ocupacion(ant)
    vn, vn_ant = ventas_netas(mes), ventas_netas(ant)
    meta_c = reglas["meta_ventas_mensual"] * 100

    serie = []
    for k in range(5, -1, -1):
        m = sumar_meses(mes, -k)
        serie.append({"mes": nombre_mes(m, corto=True), "ventas": ventas_netas(m)["valor_c"] / 100,
                      "ocupacion": round(ocupacion(m)["valor"], 1)})

    eventos = {e["_id"]: e for e in db.eventos.find({"_id": {"$in": [v["evento_id"] for v in vn["ventas"]]}})}
    por_cat, por_canal = defaultdict(int), defaultdict(int)
    for v in vn["ventas"]:
        if v["estado"] == "pagada":
            por_cat[eventos[v["evento_id"]]["categoria"]] += v["total_c"]
            por_canal[v["canal"]] += v["total_c"]
    total_canal = sum(por_canal.values()) or 1

    desde, hasta = inicio_mes(mes), fin_mes(mes)
    intentos = db.ventas.count_documents({"fecha": {"$gte": desde, "$lte": hasta}})
    rechazadas = db.ventas.count_documents({"fecha": {"$gte": desde, "$lte": hasta}, "estado": "rechazada"})

    # Próximos eventos en venta: dónde actuar
    proximos = []
    for e in db.eventos.find({"estado": "publicado", "fecha": {"$gte": ahora()}}).sort("fecha", 1):
        resumir(e)
        e["alerta"] = e["ocupacion"] < reglas["meta_ocupacion_pct"] and e["dias_restantes"] <= 30
        proximos.append(e)

    return {
        "mes": mes,
        "ocupacion": oc, "ocupacion_ant": oc_ant["valor"], "meta_ocupacion": reglas["meta_ocupacion_pct"],
        "bajo_meta": [e for e in oc["eventos"] if e["ocupacion"] < reglas["meta_ocupacion_pct"]],
        "ventas": vn, "ventas_ant_c": vn_ant["valor_c"],
        "ventas_var": ((vn["valor_c"] - vn_ant["valor_c"]) / vn_ant["valor_c"] * 100) if vn_ant["valor_c"] else None,
        "meta_c": meta_c, "cumplimiento": vn["valor_c"] / meta_c * 100 if meta_c else 0,
        "faltante_c": max(meta_c - vn["valor_c"], 0),
        "ticket_promedio_c": vn["valor_c"] // vn["numero"] if vn["numero"] else 0,
        "serie": serie,
        "categorias": [{"categoria": k, "valor": v / 100} for k, v in sorted(por_cat.items(), key=lambda x: -x[1])],
        "canales": [{"canal": k, "valor_c": v, "pct": round(v / total_canal * 100, 1)} for k, v in sorted(por_canal.items())],
        "rechazo_pct": rechazadas / intentos * 100 if intentos else 0, "rechazadas": rechazadas,
        "solicitudes_abiertas": db.solicitudes.count_documents({"estado": {"$in": ["abierta", "en_proceso"]}}),
        "clientes_nuevos": db.clientes.count_documents({"fecha_registro": {"$gte": desde, "$lte": hasta}}),
        "proximos": proximos[:8],
        "fichas": FICHAS,
    }


def meses_disponibles(n=12):
    hoy = inicio_mes(datetime.now())
    return [sumar_meses(hoy, k) for k in range(2, -n, -1)]
