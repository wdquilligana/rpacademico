from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from core.auth import requiere_rol, tiene_rol
from core.db import get_db
from core.utils import ReglaNegocioError, a_centavos, a_dolares, oid

from . import services
from .forms import EventoForm, LocalidadForm
from .recintos import CIUDADES, PLANOS, RECINTOS, buscar, plano_de

FILTROS = [("", "Todos"), ("publicado", "En venta"), ("agotado", "Agotados"), ("borrador", "Borradores"),
           ("finalizado", "Finalizados"), ("cancelado", "Cancelados")]



def _catalogo():
    return {"recintos": [list(r[:3]) for r in RECINTOS], "ciudades": CIUDADES}

def lista(request):
    estado = request.GET.get("estado", "")
    categoria = request.GET.get("categoria", "")
    q = request.GET.get("q", "")
    todos = services.listar(texto=q, categoria=categoria)
    conteo = {k: 0 for k, _ in FILTROS}
    for e in todos:
        conteo[e["estado_visible"]] = conteo.get(e["estado_visible"], 0) + 1
    conteo[""] = len(todos)
    eventos = [e for e in todos if not estado or e["estado_visible"] == estado]
    proximos = [e for e in eventos if e["estado_visible"] in ("publicado", "agotado", "borrador")]
    pasados = [e for e in eventos if e["estado_visible"] in ("finalizado", "cancelado")][::-1]
    return render(request, "eventos/lista.html", {
        "proximos": proximos, "pasados": pasados, "filtro": estado, "categoria": categoria, "q": q,
        "filtros": [(k, n, conteo.get(k, 0)) for k, n in FILTROS], "categorias": services.CATEGORIAS,
    })


def _errores(form, exc):
    if isinstance(exc.regla, dict):
        for campo, msg in exc.regla.items():
            form.add_error(campo if campo in form.fields else None, msg)
    else:
        form.add_error(None, exc.mensaje)


def _organizadores():
    return list(get_db().usuarios.find({"rol": "organizador"}).sort("empresa", 1))


def _datos(form):
    d = dict(form.cleaned_data)
    org = get_db().usuarios.find_one({"_id": oid(d.get("organizador_id"))}) if d.get("organizador_id") else None
    d["organizador"] = org["empresa"] if org else ""
    return d


def _guardar_afiche(request, form, evento_id):
    archivo = form.cleaned_data.get("afiche")
    if archivo:
        services.poner_afiche(evento_id, archivo.read(), archivo.content_type, archivo.name, request.usuario["username"])


@requiere_rol()
def nuevo(request):
    form = EventoForm(request.POST or None, request.FILES or None, organizadores=_organizadores())
    if request.method == "POST":
        if form.is_valid():
            try:
                ev = services.crear_evento(_datos(form), request.usuario["username"])
                _guardar_afiche(request, form, ev["_id"])
                messages.success(request, f"Evento {ev['codigo']} creado como borrador. Ahora agrega sus localidades.")
                return redirect("eventos:detalle", evento_id=ev["_id"])
            except ReglaNegocioError as exc:
                _errores(form, exc)
        messages.error(request, "Revisa los campos marcados en rojo.")
    return render(request, "eventos/form.html", {"form": form, "titulo": "Nuevo evento", **_catalogo()})


@requiere_rol()
def editar(request, evento_id):
    ev = get_db().eventos.find_one({"_id": oid(evento_id)})
    if not ev:
        messages.error(request, "El evento no existe.")
        return redirect("eventos:lista")
    form = EventoForm(request.POST or None, request.FILES or None, organizadores=_organizadores(),
                      initial={**ev, "organizador_id": str(ev.get("organizador_id") or ""), "plano": plano_de(ev)})
    if request.method == "POST":
        if form.is_valid():
            try:
                services.actualizar_evento(ev["_id"], _datos(form))
                _guardar_afiche(request, form, ev["_id"])
                messages.success(request, "Datos del evento actualizados.")
                return redirect("eventos:detalle", evento_id=ev["_id"])
            except ReglaNegocioError as exc:
                _errores(form, exc)
        messages.error(request, "Revisa los campos marcados en rojo.")
    return render(request, "eventos/form.html", {"form": form, "titulo": "Editar evento", "evento": ev, **_catalogo()})


def detalle(request, evento_id):
    db = get_db()
    ev = db.eventos.find_one({"_id": oid(evento_id)})
    if not ev:
        messages.error(request, "El evento no existe.")
        return redirect("eventos:lista")
    services.resumir(ev)
    ventas = list(db.ventas.find({"evento_id": ev["_id"]}).sort("fecha", -1))
    clientes = {c["_id"]: c for c in db.clientes.find({"_id": {"$in": [v["cliente_id"] for v in ventas[:12]]}})}
    for v in ventas:
        v["cliente"] = clientes.get(v["cliente_id"])
    pagadas = [v for v in ventas if v["estado"] == "pagada"]
    ingresos = sum(v["total_c"] for v in pagadas)
    ajustes = list(db.transacciones.find({"evento_id": ev["_id"], "tipo": "AJUSTE_PRECIO"}).sort("fecha", -1))
    ingresados = db.tickets.count_documents({"evento_id": ev["_id"], "estado": "usado"})
    por_loc = {}
    for v in pagadas:
        for it in v["items"]:
            por_loc[it["localidad"]] = por_loc.get(it["localidad"], 0) + it["importe_c"]
    for l in ev["localidades"]:
        l["ingresos_c"] = por_loc.get(l["codigo"], 0)
    return render(request, "eventos/detalle.html", {
        "evento": ev, "ventas": ventas[:12], "n_ventas": len(pagadas), "ingresos_c": ingresos,
        "cargo_c": sum(v["cargo_c"] for v in pagadas), "ajustes": ajustes, "ingresados": ingresados,
        "por_reembolsar": len(pagadas) if ev["estado"] == "cancelado" else 0,
        "form_loc": LocalidadForm(), "es_gerente": tiene_rol(request),
        "plano": dict(PLANOS).get(plano_de(ev)), "sugeridas": [n for n in (buscar(ev["recinto"]) or {}).get("localidades", [])
                                                             if n.lower() not in {l["nombre"].lower() for l in ev["localidades"]}],
    })


@require_POST
@requiere_rol()
def localidad(request, evento_id):
    form = LocalidadForm(request.POST)
    if form.is_valid():
        d = form.cleaned_data
        try:
            loc = services.agregar_localidad(evento_id, d["nombre"], a_centavos(d["precio"]), d["aforo"],
                                             a_centavos(d["precio_minimo"]) if d["precio_minimo"] else None)
            messages.success(request, f"Localidad {loc['nombre']} agregada con {loc['aforo']} cupos.")
        except ReglaNegocioError as exc:
            messages.error(request, exc.mensaje)
    else:
        messages.error(request, "Completa nombre, precio y aforo de la localidad.")
    return redirect("eventos:detalle", evento_id=evento_id)


@require_POST
@requiere_rol()
def aforo(request, evento_id):
    try:
        services.ajustar_aforo(evento_id, request.POST.get("codigo"), int(request.POST.get("aforo") or 0))
        messages.success(request, "Aforo actualizado.")
    except (ReglaNegocioError, ValueError) as exc:
        messages.error(request, getattr(exc, "mensaje", "Ingresa un número válido."))
    return redirect("eventos:detalle", evento_id=evento_id)


@require_POST
@requiere_rol()
def precio(request, evento_id):
    try:
        tx = services.cambiar_precio(evento_id, request.POST.get("codigo"), a_centavos(request.POST.get("precio")),
                                     request.usuario["username"], "Ajuste manual.")
        messages.success(request, f"Precio actualizado (transacción {tx['codigo']}).")
    except ReglaNegocioError as exc:
        messages.error(request, exc.mensaje)
    return redirect("eventos:detalle", evento_id=evento_id)


@require_POST
@requiere_rol()
def publicar(request, evento_id):
    try:
        services.publicar(evento_id, request.usuario["username"])
        messages.success(request, "Evento publicado: ya aparece en la tienda online y en taquilla.")
    except ReglaNegocioError as exc:
        messages.error(request, exc.mensaje)
    return redirect("eventos:detalle", evento_id=evento_id)


@require_POST
@requiere_rol()
def cancelar(request, evento_id):
    try:
        services.cancelar(evento_id, request.usuario["username"], request.POST.get("motivo", ""))
        messages.success(request, "Evento cancelado. Ya puedes reembolsar las compras.")
    except ReglaNegocioError as exc:
        messages.error(request, exc.mensaje)
    return redirect("eventos:detalle", evento_id=evento_id)


@require_POST
@requiere_rol()
def reembolsar_todas(request, evento_id):
    from ventas.services import reembolsar

    hechas, errores = 0, 0
    for v in get_db().ventas.find({"evento_id": oid(evento_id), "estado": "pagada"}):
        try:
            reembolsar(v["_id"], request.usuario["username"], "Evento cancelado por el organizador.")
            hechas += 1
        except ReglaNegocioError:
            errores += 1
    if hechas:
        messages.success(request, f"Se reembolsaron {hechas} compras y se anularon sus tickets.")
    if errores:
        messages.error(request, f"{errores} compras no se pudieron reembolsar.")
    return redirect("eventos:detalle", evento_id=evento_id)
