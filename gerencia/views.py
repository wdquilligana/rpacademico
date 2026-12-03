from datetime import datetime

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from core.auth import requiere_rol
from core.db import get_db
from core.utils import ReglaNegocioError, ahora, formato_dinero, oid, sumar_meses
from eventos.services import cambiar_precio, resumir

from . import dss, mis


def panel(request):
    try:
        mes = datetime.strptime(request.GET.get("mes", ""), "%Y-%m")
    except ValueError:
        mes = ahora()
        if mes.day <= 5:  # a inicios de mes se muestra el último mes cerrado
            mes = sumar_meses(mes, -1)
    datos = mis.panel(mes)
    return render(request, "gerencia/panel.html", {**datos, "meses": mis.meses_disponibles(),
                                                   "mes_sel": datos["mes"].strftime("%Y-%m")})


def _float(valor, defecto):
    try:
        return float(valor)
    except (TypeError, ValueError):
        return defecto


def precios(request):
    db = get_db()
    eventos = [resumir(e) for e in db.eventos.find({"estado": "publicado", "fecha": {"$gt": ahora()}}).sort("fecha", 1)]
    eventos = [e for e in eventos if e["venta_abierta"] and e["dias_restantes"] >= 2]
    # Por defecto: el evento más cercano que está bajo la meta de ocupación
    sugerido = next((e for e in eventos if e["ocupacion"] < 70), eventos[0] if eventos else None)
    evento_id = request.GET.get("evento") or (str(sugerido["_id"]) if sugerido else "")
    elasticidad = _float(request.GET.get("elasticidad"), 1.4)
    ajuste = _float(request.GET.get("ajuste"), 0)
    ocup = _float(request.GET.get("ocupacion"), 70)
    a = dss.analizar(evento_id, request.GET.get("localidad", ""), elasticidad, ajuste, ocup) if evento_id else None
    historial = list(db.decisiones.find().sort("fecha", -1).limit(6))
    nombres = {e["_id"]: e["nombre"] for e in db.eventos.find({}, {"nombre": 1})}
    for h in historial:
        h["evento_nombre"] = nombres.get(h["evento_id"])
    return render(request, "gerencia/precios.html", {"eventos": eventos, "evento_id": evento_id, "a": a,
                                                     "historial": historial})


def _desde_post(request):
    return dss.analizar(request.POST.get("evento"), request.POST.get("localidad"),
                        _float(request.POST.get("elasticidad"), 1.4), _float(request.POST.get("ajuste"), 0),
                        _float(request.POST.get("ocupacion"), 70))


def _volver(request):
    p = request.POST
    return redirect(f"/panel/precios/?evento={p.get('evento')}&localidad={p.get('localidad')}&elasticidad={p.get('elasticidad')}"
                    f"&ajuste={p.get('ajuste')}&ocupacion={p.get('ocupacion')}")


def _guardar(request, a, aplicada):
    rec = a["recomendada"]
    get_db().decisiones.insert_one({
        "fecha": ahora(), "usuario": request.usuario["username"], "evento_id": a["evento"]["_id"],
        "localidad": a["loc"]["codigo"], "localidad_nombre": a["loc"]["nombre"],
        "precio_actual_c": a["loc"]["precio_c"],
        "supuestos": {"elasticidad": a["elasticidad"], "ajuste_demanda": a["ajuste"], "ocupacion_min": a["ocup_min"]},
        "datos": {"ritmo_diario": round(a["ritmo"], 2), "dias_restantes": round(a["dias"], 1),
                  "disponibles": a["loc"]["disponibles"]},
        "recomendada": {k: rec[k] for k in ("clave", "nombre", "precio_c", "ingreso_c", "ocupacion", "vendidas_extra")},
        "alternativas": len(a["alternativas"]), "justificacion": a["explicacion"], "aplicada": aplicada,
    })


@require_POST
@requiere_rol()
def guardar(request):
    a = _desde_post(request)
    if not a or not a["recomendada"]:
        messages.error(request, "No hay una estrategia factible para guardar. Ajusta los supuestos.")
    else:
        _guardar(request, a, False)
        messages.success(request, f"Análisis guardado: «{a['recomendada']['nombre']}» para {a['loc']['nombre']}.")
    return _volver(request)


@require_POST
@requiere_rol()
def aplicar(request):
    """Integración DSS → TPS: la estrategia elegida cambia el precio de venta de la localidad."""
    a = _desde_post(request)
    if not a or not a["recomendada"]:
        messages.error(request, "No hay una estrategia factible para aplicar.")
        return _volver(request)
    rec = a["recomendada"]
    if rec["precio_c"] == a["loc"]["precio_c"]:
        _guardar(request, a, True)
        messages.success(request, "La recomendación es mantener el precio: no hay cambios que aplicar. Análisis guardado.")
        return _volver(request)
    try:
        tx = cambiar_precio(a["evento"]["_id"], a["loc"]["codigo"], rec["precio_c"], request.usuario["username"],
                            f"Estrategia DSS: {rec['nombre']}.")
        _guardar(request, a, True)
        messages.success(request, f"Precio de {a['loc']['nombre']} actualizado a {formato_dinero(rec['precio_c'])} "
                                  f"(transacción {tx['codigo']}). Ya se aplica en la tienda y en taquilla.")
    except ReglaNegocioError as exc:
        messages.error(request, exc.mensaje)
    return _volver(request)
