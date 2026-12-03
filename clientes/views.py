from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from core.auth import requiere_rol, tiene_rol
from core.db import get_db
from core.utils import ReglaNegocioError, ahora, oid

from . import services
from .forms import ClienteForm, SolicitudForm


def lista(request):
    q = request.GET.get("q", "")
    db = get_db()
    clientes = services.buscar(q)
    stats = {}
    for v in db.ventas.find({"estado": "pagada"}, {"cliente_id": 1, "total_c": 1, "cantidad": 1, "fecha": 1}):
        s = stats.setdefault(v["cliente_id"], {"compras": 0, "total_c": 0, "entradas": 0, "ultima": None})
        s["compras"] += 1
        s["total_c"] += v["total_c"]
        s["entradas"] += v["cantidad"]
        s["ultima"] = max(filter(None, [s["ultima"], v["fecha"]]))
    for c in clientes:
        c["stats"] = stats.get(c["_id"], {"compras": 0, "total_c": 0, "entradas": 0, "ultima": None})
    if request.GET.get("orden") == "valor":
        clientes.sort(key=lambda c: -c["stats"]["total_c"])
    return render(request, "clientes/lista.html", {"clientes": clientes, "q": q, "orden": request.GET.get("orden", ""),
                                                   "total": db.clientes.count_documents({}),
                                                   "con_compras": len(stats)})


def _errores(form, exc):
    if isinstance(exc.regla, dict):
        for campo, msg in exc.regla.items():
            form.add_error(campo if campo in form.fields else None, msg)
    else:
        form.add_error(None, exc.mensaje)


@requiere_rol()
def nuevo(request):
    form = ClienteForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            try:
                c = services.crear_cliente(form.cleaned_data, request.usuario["username"])
                messages.success(request, f"Cliente {c['codigo']} registrado.")
                return redirect("clientes:detalle", cliente_id=c["_id"])
            except ReglaNegocioError as exc:
                _errores(form, exc)
        messages.error(request, "Revisa los campos marcados en rojo.")
    return render(request, "clientes/form.html", {"form": form, "titulo": "Nuevo cliente"})


@requiere_rol()
def editar(request, cliente_id):
    c = get_db().clientes.find_one({"_id": oid(cliente_id)})
    form = ClienteForm(request.POST or None, initial=c)
    if request.method == "POST":
        if form.is_valid():
            try:
                services.actualizar_cliente(c["_id"], form.cleaned_data)
                messages.success(request, "Datos del cliente actualizados.")
                return redirect("clientes:detalle", cliente_id=c["_id"])
            except ReglaNegocioError as exc:
                _errores(form, exc)
        messages.error(request, "Revisa los campos marcados en rojo.")
    return render(request, "clientes/form.html", {"form": form, "titulo": "Editar cliente", "cliente": c})


def detalle(request, cliente_id):
    db = get_db()
    c = db.clientes.find_one({"_id": oid(cliente_id)})
    if not c:
        messages.error(request, "El cliente no existe.")
        return redirect("clientes:lista")
    ventas = list(db.ventas.find({"cliente_id": c["_id"]}).sort("fecha", -1))
    pagadas = [v for v in ventas if v["estado"] == "pagada"]
    tickets = list(db.tickets.find({"cliente_id": c["_id"]}).sort("fecha_emision", -1))
    eventos = {e["_id"]: e for e in db.eventos.find({"_id": {"$in": list({t["evento_id"] for t in tickets})}})}
    for t in tickets:
        t["evento"] = eventos.get(t["evento_id"])
    proximos = [t for t in tickets if t["estado"] == "valido" and t["evento"] and t["evento"]["fecha"] >= ahora()]
    return render(request, "clientes/detalle.html", {
        "cliente": c, "ventas": ventas, "total_c": sum(v["total_c"] for v in pagadas), "compras": len(pagadas),
        "entradas": sum(v["cantidad"] for v in pagadas), "proximos": proximos[:8],
        "solicitudes": list(db.solicitudes.find({"cliente_id": c["_id"]}).sort("fecha", -1)),
        "categorias": sorted({e["categoria"] for e in eventos.values()}),
    })


# ---- Atención al cliente -----------------------------------------------------------

ESTADOS = [("", "Pendientes"), ("abierta", "Abiertas"), ("en_proceso", "En proceso"), ("resuelta", "Resueltas"),
           ("rechazada", "Rechazadas"), ("todas", "Todas")]


def solicitudes(request):
    db = get_db()
    estado = request.GET.get("estado", "")
    f = {}
    if estado == "":
        f["estado"] = {"$in": ["abierta", "en_proceso"]}
    elif estado != "todas":
        f["estado"] = estado
    sols = list(db.solicitudes.find(f).sort([("fecha", -1)]))
    orden = {"alta": 0, "media": 1, "baja": 2}
    sols.sort(key=lambda s: (s["estado"] in ("resuelta", "rechazada"), orden.get(s["prioridad"], 1), s["fecha"]))
    clientes = {c["_id"]: c for c in db.clientes.find({"_id": {"$in": [s["cliente_id"] for s in sols]}})}
    ventas = {v["_id"]: v for v in db.ventas.find({"_id": {"$in": [s["venta_id"] for s in sols if s.get("venta_id")]}})}
    momento = ahora()
    for s in sols:
        s["cliente"] = clientes.get(s["cliente_id"])
        s["venta"] = ventas.get(s.get("venta_id"))
        fin = s.get("fecha_cierre") or momento
        s["horas"] = int((fin - s["fecha"]).total_seconds() // 3600)
    todas = list(db.solicitudes.find())
    cerradas = [s for s in todas if s.get("fecha_primera_respuesta")]
    prom = (sum((s["fecha_primera_respuesta"] - s["fecha"]).total_seconds() for s in cerradas) / len(cerradas) / 3600) if cerradas else 0
    conteo = {k: sum(1 for s in todas if s["estado"] == k) for k in ("abierta", "en_proceso", "resuelta", "rechazada")}
    conteo[""] = conteo["abierta"] + conteo["en_proceso"]
    conteo["todas"] = len(todas)
    return render(request, "clientes/solicitudes.html", {
        "solicitudes": sols, "estado": estado, "filtros": [(k, n, conteo.get(k, 0)) for k, n in ESTADOS],
        "prom_respuesta": prom, "tipos": services.TIPOS_SOLICITUD, "conteo": conteo,
    })


@requiere_rol()
def nueva_solicitud(request):
    db = get_db()
    form = SolicitudForm(request.POST or None, clientes=list(db.clientes.find().sort("apellidos", 1)),
                         initial={"cliente": request.GET.get("cliente", ""), "venta": request.GET.get("venta", ""),
                                  "tipo": request.GET.get("tipo", "consulta")})
    if request.method == "POST":
        if form.is_valid():
            d = form.cleaned_data
            try:
                s = services.crear_solicitud(d["cliente"], d["tipo"], d["asunto"], d["detalle"],
                                             request.usuario["username"], d["venta"], d["prioridad"])
                messages.success(request, f"Solicitud {s['codigo']} registrada.")
                return redirect("clientes:solicitud", solicitud_id=s["_id"])
            except ReglaNegocioError as exc:
                form.add_error(None, exc.mensaje)
        messages.error(request, "Revisa los datos de la solicitud.")
    return render(request, "clientes/solicitud_form.html", {"form": form})


def solicitud(request, solicitud_id):
    db = get_db()
    s = db.solicitudes.find_one({"_id": oid(solicitud_id)})
    if not s:
        messages.error(request, "La solicitud no existe.")
        return redirect("clientes:solicitudes")
    venta = db.ventas.find_one({"_id": s["venta_id"]}) if s.get("venta_id") else None
    evento = db.eventos.find_one({"_id": venta["evento_id"]}) if venta else None
    return render(request, "clientes/solicitud.html", {
        "s": s, "cliente": db.clientes.find_one({"_id": s["cliente_id"]}), "venta": venta, "evento": evento,
        "tipo_nombre": services.TIPOS_SOLICITUD[s["tipo"]], "puede": tiene_rol(request),
        "abierta": s["estado"] in ("abierta", "en_proceso"),
    })


@require_POST
@requiere_rol()
def responder(request, solicitud_id):
    accion = request.POST.get("accion", "responder")
    try:
        if accion == "reembolso":
            tx = services.aprobar_reembolso(solicitud_id, request.usuario["username"])
            messages.success(request, f"Reembolso aprobado ({tx['codigo']}). Se anularon los tickets y los cupos "
                                      "volvieron al inventario del evento.")
        else:
            estado = {"responder": "en_proceso", "resolver": "resuelta", "rechazar": "rechazada"}[accion]
            services.responder(solicitud_id, request.usuario["username"], request.POST.get("texto", ""), estado)
            messages.success(request, {"en_proceso": "Respuesta enviada al cliente.", "resuelta": "Solicitud resuelta.",
                                       "rechazada": "Solicitud rechazada con su motivo."}[estado])
    except ReglaNegocioError as exc:
        messages.error(request, exc.mensaje)
    return redirect("clientes:solicitud", solicitud_id=solicitud_id)
