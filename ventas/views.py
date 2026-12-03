from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from clientes import services as clientes
from core.auth import requiere_rol, tiene_rol
from core.db import get_db
from core.ledger import TIPOS
from core.utils import ReglaNegocioError, a_centavos, ahora, formato_dinero, inicio_mes, oid
from eventos.services import resumir

from . import services


def _datos_pago(post):
    return {"numero": post.get("tarjeta_numero", ""), "vencimiento": post.get("tarjeta_vence", ""),
            "cvv": post.get("tarjeta_cvv", ""), "referencia": post.get("referencia", ""),
            "recibido_c": a_centavos(post.get("recibido") or 0)}


def _items(post, evento):
    items = {}
    for l in evento["localidades"]:
        try:
            n = int(post.get(f"cant_{l['codigo']}") or 0)
        except ValueError:
            n = 0
        if n:
            items[l["codigo"]] = n
    return items


@requiere_rol()
def nueva(request):
    db = get_db()
    eventos = [resumir(e) for e in db.eventos.find({"estado": "publicado", "fecha": {"$gt": ahora()}}).sort("fecha", 1)]
    eventos = [e for e in eventos if e["venta_abierta"]]
    evento = next((e for e in eventos if str(e["_id"]) == request.GET.get("evento", request.POST.get("evento"))),
                  eventos[0] if eventos else None)
    valores = request.POST if request.method == "POST" else {}
    if request.method == "POST" and evento:
        try:
            cedula = request.POST.get("cedula", "").strip()
            cliente = db.clientes.find_one({"cedula": cedula})
            if not cliente:
                cliente = clientes.crear_cliente({k: request.POST.get(k, "") for k in
                                                  ("cedula", "nombres", "apellidos", "email", "telefono")},
                                                 request.usuario["username"], canal="taquilla")
            venta = services.vender(evento["_id"], _items(request.POST, evento), cliente["_id"],
                                    request.POST.get("metodo"), _datos_pago(request.POST),
                                    request.usuario["username"], canal="taquilla")
            extra = ""
            if venta["metodo"] == "efectivo":
                extra = f" Cambio: {formato_dinero(venta['pago']['cambio_c'])}."
            messages.success(request, f"Venta {venta['codigo']} pagada: {venta['cantidad']} entrada(s) emitidas.{extra}")
            return redirect("ventas:detalle", codigo=venta["codigo"])
        except ReglaNegocioError as exc:
            messages.error(request, exc.mensaje)
    return render(request, "ventas/nueva.html", {"eventos": eventos, "evento": evento, "v": valores,
                                                 "metodos": services.METODOS})


def lista(request):
    db = get_db()
    f = {}
    estado, canal, q = request.GET.get("estado", ""), request.GET.get("canal", ""), request.GET.get("q", "").strip()
    if estado:
        f["estado"] = estado
    if canal:
        f["canal"] = canal
    if q:
        f["$or"] = [{"codigo": {"$regex": q, "$options": "i"}}, {"evento_nombre": {"$regex": q, "$options": "i"}}]
    ventas = list(db.ventas.find(f).sort("fecha", -1).limit(150))
    clientes_map = {c["_id"]: c for c in db.clientes.find({"_id": {"$in": [v["cliente_id"] for v in ventas]}})}
    for v in ventas:
        v["cliente"] = clientes_map.get(v["cliente_id"])
    mes = inicio_mes(ahora())
    del_mes = list(db.ventas.find({"fecha": {"$gte": mes}}))
    pagadas = [v for v in del_mes if v["estado"] == "pagada"]
    return render(request, "ventas/lista.html", {
        "ventas": ventas, "estado": estado, "canal": canal, "q": q,
        "mes_total_c": sum(v["total_c"] for v in pagadas), "mes_entradas": sum(v["cantidad"] for v in pagadas),
        "mes_cargo_c": sum(v["cargo_c"] for v in pagadas),
        "mes_rechazadas": sum(1 for v in del_mes if v["estado"] == "rechazada"),
    })


def _contexto_venta(venta):
    db = get_db()
    evento = db.eventos.find_one({"_id": venta["evento_id"]})
    resumir(evento)
    return {"venta": venta, "evento": evento, "cliente": db.clientes.find_one({"_id": venta["cliente_id"]}),
            "tickets": list(db.tickets.find({"venta_id": venta["_id"]})),
            "transacciones": list(db.transacciones.find({"venta_id": venta["_id"]}).sort("fecha", 1))}


def detalle(request, codigo):
    venta = get_db().ventas.find_one({"codigo": codigo})
    if not venta:
        messages.error(request, "No existe una venta con ese código.")
        return redirect("ventas:lista")
    ctx = _contexto_venta(venta)
    ctx["puede_reembolsar"] = tiene_rol(request) and venta["estado"] == "pagada"
    return render(request, "ventas/detalle.html", ctx)


def tickets(request, codigo):
    venta = get_db().ventas.find_one({"codigo": codigo})
    if not venta:
        return redirect("ventas:lista")
    return render(request, "ventas/tickets.html", _contexto_venta(venta))


@require_POST
@requiere_rol()
def reembolsar(request, codigo):
    venta = get_db().ventas.find_one({"codigo": codigo})
    try:
        tx = services.reembolsar(venta["_id"], request.usuario["username"], request.POST.get("motivo", "").strip())
        messages.success(request, f"Reembolso aplicado ({tx['codigo']}): tickets anulados y cupos devueltos al evento.")
    except (ReglaNegocioError, TypeError) as exc:
        messages.error(request, getattr(exc, "mensaje", "No se pudo reembolsar."))
    return redirect("ventas:detalle", codigo=codigo)


@requiere_rol()
def acceso(request):
    db = get_db()
    resultado = None
    if request.method == "POST":
        try:
            ctx = services.registrar_ingreso(request.POST.get("codigo"), request.usuario["username"])
            resultado = {"ok": True, **ctx}
        except ReglaNegocioError as exc:
            resultado = {"ok": False, "mensaje": exc.mensaje, **(exc.regla or {})}
    hoy0 = ahora().replace(hour=0, minute=0, second=0)
    eventos_hoy = []
    for e in db.eventos.find({"estado": "publicado", "fecha": {"$gte": hoy0, "$lt": hoy0.replace(hour=23, minute=59)}}):
        resumir(e)
        e["ingresados"] = db.tickets.count_documents({"evento_id": e["_id"], "estado": "usado"})
        eventos_hoy.append(e)
    recientes = list(db.transacciones.find({"tipo": "CHECKIN"}).sort("fecha", -1).limit(10))
    nombres = {e["_id"]: e["nombre"] for e in db.eventos.find({}, {"nombre": 1})}
    for r in recientes:
        r["evento_nombre"] = nombres.get(r["evento_id"])
    return render(request, "ventas/acceso.html", {"resultado": resultado, "eventos_hoy": eventos_hoy,
                                                  "recientes": recientes})


def transacciones(request):
    db = get_db()
    f = {}
    tipo, estado, q = request.GET.get("tipo", ""), request.GET.get("estado", ""), request.GET.get("q", "").strip()
    if tipo:
        f["tipo"] = tipo
    if estado:
        f["estado"] = estado
    if q:
        f["$or"] = [{"codigo": {"$regex": q, "$options": "i"}}, {"descripcion": {"$regex": q, "$options": "i"}}]
    txs = list(db.transacciones.find(f).sort("fecha", -1).limit(200))
    ventas = {v["_id"]: v["codigo"] for v in db.ventas.find({"_id": {"$in": [t["venta_id"] for t in txs if t.get("venta_id")]}}, {"codigo": 1})}
    eventos = {e["_id"]: e for e in db.eventos.find({}, {"nombre": 1, "codigo": 1})}
    for t in txs:
        t["venta_codigo"] = ventas.get(t.get("venta_id"))
        t["evento"] = eventos.get(t.get("evento_id"))
    return render(request, "ventas/transacciones.html", {
        "txs": txs, "tipos": [(k, v[0]) for k, v in TIPOS.items()], "tipo": tipo, "estado": estado, "q": q,
        "total": db.transacciones.count_documents({}),
        "rechazadas": db.transacciones.count_documents({"estado": "rechazada"}),
    })


# ---- Transferencias por verificar -------------------------------------------------

@requiere_rol()
def transferencias(request):
    services.expirar_transferencias()
    db = get_db()
    pendientes = list(db.ventas.find({"estado": "pendiente"}).sort("fecha", 1))
    procesadas = list(db.ventas.find({"metodo": "transferencia", "canal": "online", "verificacion": {"$exists": True}})
                      .sort("verificacion.fecha", -1).limit(15))
    clientes_ = {c["_id"]: c for c in db.clientes.find({"_id": {"$in": [v["cliente_id"] for v in pendientes + procesadas]}})}
    momento = ahora()
    for v in pendientes + procesadas:
        v["cliente"] = clientes_.get(v["cliente_id"])
        if v["estado"] == "pendiente":
            v["horas_restantes"] = max(0, int((v["vence"] - momento).total_seconds() // 3600))
    return render(request, "ventas/transferencias.html", {
        "pendientes": pendientes, "procesadas": procesadas,
        "por_verificar_c": sum(v["total_c"] for v in pendientes),
        "cuenta": settings.PAGO_TRANSFERENCIA})


def _venta_pendiente(codigo):
    return get_db().ventas.find_one({"codigo": codigo})


@require_POST
@requiere_rol()
def transferencia_confirmar(request, codigo):
    venta = _venta_pendiente(codigo)
    try:
        services.confirmar_transferencia(venta["_id"] if venta else None, request.usuario["username"])
        messages.success(request, f"Transferencia de {codigo} confirmada: se emitieron los tickets y se enviaron por correo.")
    except ReglaNegocioError as exc:
        messages.error(request, exc.mensaje)
    return redirect("ventas:transferencias")


@require_POST
@requiere_rol()
def transferencia_rechazar(request, codigo):
    venta = _venta_pendiente(codigo)
    try:
        services.rechazar_transferencia(venta["_id"] if venta else None, request.usuario["username"],
                                        request.POST.get("motivo", ""))
        messages.success(request, f"Reserva {codigo} anulada: los cupos volvieron a la venta y se avisó al cliente.")
    except ReglaNegocioError as exc:
        messages.error(request, exc.mensaje)
    return redirect("ventas:transferencias")


# ---- Correos enviados ---------------------------------------------------------------

TIPOS_CORREO = {"tickets": ("Tickets", "ti-ticket", "success"), "transferencia_pendiente": ("Transferencia recibida", "ti-hourglass", "warning"),
                "transferencia_rechazada": ("Transferencia rechazada", "ti-alert-triangle", "danger"),
                "reembolso": ("Devolución", "ti-receipt-refund", "warning"), "bienvenida": ("Bienvenida", "ti-confetti", "info"),
                "recuperacion": ("Recuperar contraseña", "ti-key", "neutral"), "solicitud": ("Soporte", "ti-headset", "info")}


@requiere_rol()
def correos(request):
    db = get_db()
    tipo, q = request.GET.get("tipo", ""), request.GET.get("q", "").strip()
    f = {}
    if tipo:
        f["tipo"] = tipo
    if q:
        f["$or"] = [{"para": {"$regex": q, "$options": "i"}}, {"asunto": {"$regex": q, "$options": "i"}}]
    lista = list(db.correos.find(f, {"html": 0}).sort("fecha", -1).limit(100))
    for c in lista:
        c["tipo_info"] = TIPOS_CORREO.get(c["tipo"], (c["tipo"], "ti-mail", "neutral"))
    return render(request, "ventas/correos.html", {
        "correos": lista, "tipos": TIPOS_CORREO, "tipo": tipo, "q": q, "total": db.correos.count_documents({}),
        "smtp": "smtp" in settings.EMAIL_BACKEND, "remitente": settings.DEFAULT_FROM_EMAIL})


@requiere_rol()
def correo_ver(request, correo_id):
    c = get_db().correos.find_one({"_id": oid(correo_id)})
    if not c:
        return redirect("ventas:correos")
    c["tipo_info"] = TIPOS_CORREO.get(c["tipo"], (c["tipo"], "ti-mail", "neutral"))
    return render(request, "ventas/correo.html", {"c": c})
