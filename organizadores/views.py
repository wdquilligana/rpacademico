from datetime import timedelta

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from core.auth import requiere_rol
from core.db import get_db
from core.utils import ReglaNegocioError, ahora, oid
from eventos.services import resumir
from ventas.services import registrar_ingreso

from . import services
from .forms import OrganizadorForm


# ---- Administración (solo administrador) --------------------------------------------

@requiere_rol()
def lista(request):
    db = get_db()
    orgs = list(db.usuarios.find({"rol": "organizador"}).sort([("activo", -1), ("empresa", 1)]))
    for o in orgs:
        r = services.resumen(o)
        o["n_eventos"] = len(r["eventos"])
        o["n_activos"] = len(r["activos"])
        o["entradas"] = r["entradas"]
        o["liquidar_c"] = r["liquidar_c"]
        futuros = [e for e in r["eventos"] if e["fecha"] > ahora() and e["estado"] != "cancelado"]
        o["proximo"] = min(futuros, key=lambda e: e["fecha"]) if futuros else None
        pasados = [e for e in r["eventos"] if e["fecha"] <= ahora()]
        o["sugerir_desactivar"] = o.get("activo") and not futuros and bool(pasados)
    return render(request, "organizadores/lista.html", {"orgs": orgs,
                                                        "activos": sum(1 for o in orgs if o.get("activo"))})


def _errores(form, exc):
    if isinstance(exc.regla, dict):
        for campo, msg in exc.regla.items():
            form.add_error(campo if campo in form.fields else None, msg)
    else:
        form.add_error(None, exc.mensaje)


@requiere_rol()
def nuevo(request):
    form = OrganizadorForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            try:
                o = services.crear(form.cleaned_data, form.cleaned_data["password"], request.usuario["username"])
                messages.success(request, f"Cuenta creada para {o['empresa']}. Usuario: {o['username']}.")
                return redirect("organizadores:detalle", usuario_id=o["_id"])
            except ReglaNegocioError as exc:
                _errores(form, exc)
        messages.error(request, "Revisa los campos marcados en rojo.")
    return render(request, "organizadores/form.html", {"form": form, "titulo": "Nuevo organizador"})


@requiere_rol()
def detalle(request, usuario_id):
    db = get_db()
    o = db.usuarios.find_one({"_id": oid(usuario_id), "rol": "organizador"})
    if not o:
        messages.error(request, "El organizador no existe.")
        return redirect("organizadores:lista")
    form = OrganizadorForm(request.POST or None, initial=o)
    if request.method == "POST":
        if form.is_valid():
            try:
                services.actualizar(o["_id"], form.cleaned_data, request.usuario["username"], form.cleaned_data["password"])
                messages.success(request, "Datos del organizador actualizados.")
                return redirect("organizadores:detalle", usuario_id=o["_id"])
            except ReglaNegocioError as exc:
                _errores(form, exc)
        messages.error(request, "Revisa los campos marcados en rojo.")
    return render(request, "organizadores/detalle.html", {"o": o, "form": form, **services.resumen(o)})


@require_POST
@requiere_rol()
def estado(request, usuario_id):
    activar = request.POST.get("accion") == "activar"
    try:
        services.cambiar_estado(usuario_id, activar, request.usuario["username"], request.POST.get("motivo", ""))
        messages.success(request, "Cuenta reactivada: el organizador ya puede ingresar." if activar else
                         "Cuenta desactivada: el organizador ya no puede ingresar hasta que la reactives.")
    except ReglaNegocioError as exc:
        messages.error(request, exc.mensaje)
    return redirect("organizadores:detalle", usuario_id=usuario_id)


@require_POST
@requiere_rol()
def eliminar(request, usuario_id):
    try:
        services.eliminar(usuario_id)
        messages.success(request, "Cuenta eliminada.")
        return redirect("organizadores:lista")
    except ReglaNegocioError as exc:
        messages.error(request, exc.mensaje)
        return redirect("organizadores:detalle", usuario_id=usuario_id)


# ---- Portal del organizador ----------------------------------------------------------

def _yo(request):
    return get_db().usuarios.find_one({"_id": oid(request.usuario.get("id"))})


def portal(request):
    yo = _yo(request)
    r = services.resumen(yo)
    return render(request, "organizadores/portal.html", {"yo": yo, **r})


def portal_evento(request, evento_id):
    db = get_db()
    yo = _yo(request)
    ev = db.eventos.find_one({"_id": oid(evento_id), "organizador_id": yo["_id"]})
    if not ev:
        messages.error(request, "Ese evento no pertenece a tu cuenta.")
        return redirect("portal")
    resumir(ev)
    ventas = list(db.ventas.find({"evento_id": ev["_id"], "estado": "pagada"}).sort("fecha", 1))
    por_loc = {}
    for v in ventas:
        for it in v["items"]:
            d = por_loc.setdefault(it["localidad"], {"entradas": 0, "importe_c": 0})
            d["entradas"] += it["cantidad"]
            d["importe_c"] += it["importe_c"]
    for l in ev["localidades"]:
        l["liq"] = por_loc.get(l["codigo"], {"entradas": 0, "importe_c": 0})
    # Ventas por día (últimos 30 días de venta)
    dias = {}
    for v in ventas:
        k = v["fecha"].strftime("%d/%m")
        dias[k] = dias.get(k, 0) + v["cantidad"]
    serie = [{"dia": k, "entradas": n} for k, n in list(dias.items())[-30:]]
    canal = {"online": sum(v["cantidad"] for v in ventas if v["canal"] == "online"),
             "taquilla": sum(v["cantidad"] for v in ventas if v["canal"] == "taquilla")}
    return render(request, "organizadores/portal_evento.html", {
        "evento": ev, "liquidar_c": sum(v["subtotal_c"] for v in ventas), "compras": len(ventas),
        "ingresados": db.tickets.count_documents({"evento_id": ev["_id"], "estado": "usado"}),
        "serie": serie, "canal": canal,
        "ultimas": list(db.ventas.find({"evento_id": ev["_id"], "estado": "pagada"}).sort("fecha", -1).limit(8)),
    })


def portal_acceso(request):
    db = get_db()
    yo = _yo(request)
    mis = [e["_id"] for e in db.eventos.find({"organizador_id": yo["_id"]}, {"_id": 1})]
    resultado = None
    if request.method == "POST":
        codigo = (request.POST.get("codigo") or "").strip().upper()
        codigo = codigo if codigo.startswith("TD-") else "TD-" + codigo
        t = db.tickets.find_one({"codigo": codigo})
        if t and t["evento_id"] not in mis:
            resultado = {"ok": False, "resultado": "invalido", "mensaje": "Este ticket es de un evento que no pertenece a tu cuenta."}
        else:
            try:
                resultado = {"ok": True, **registrar_ingreso(codigo, request.usuario["username"])}
            except ReglaNegocioError as exc:
                resultado = {"ok": False, "mensaje": exc.mensaje, **(exc.regla or {})}
    hoy0 = ahora().replace(hour=0, minute=0, second=0)
    eventos_hoy = []
    for e in db.eventos.find({"_id": {"$in": mis}, "estado": "publicado", "fecha": {"$gte": hoy0, "$lt": hoy0 + timedelta(days=1)}}):
        resumir(e)
        e["ingresados"] = db.tickets.count_documents({"evento_id": e["_id"], "estado": "usado"})
        eventos_hoy.append(e)
    recientes = list(db.transacciones.find({"tipo": "CHECKIN", "evento_id": {"$in": mis}}).sort("fecha", -1).limit(10))
    nombres = {e["_id"]: e["nombre"] for e in db.eventos.find({"_id": {"$in": mis}}, {"nombre": 1})}
    for r in recientes:
        r["evento_nombre"] = nombres.get(r["evento_id"])
    return render(request, "ventas/acceso.html", {"resultado": resultado, "eventos_hoy": eventos_hoy,
                                                  "recientes": recientes, "portal": True})
