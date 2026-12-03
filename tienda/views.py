"""Tienda online pública: la pantalla principal de TicketDrams para los clientes.

Usa los mismos servicios del ERP (ventas.vender, clientes.crear_solicitud), así
que cada compra online descuenta el inventario, registra la transacción y
emite los tickets igual que la taquilla.
"""
import re
import secrets
from datetime import datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from clientes.cuentas import (SESION, autenticar, cliente_actual, cliente_por_token, iniciar_sesion, registrar,
                              requiere_cliente, restablecer, solicitar_recuperacion)
from core import correo
from clientes.services import crear_solicitud
from core.db import get_db
from core.utils import ReglaNegocioError, ahora, oid
from eventos.services import CATEGORIAS, resumir
from core.media import guardar_imagen
from eventos import asientos
from eventos.recintos import plano_de
from ventas.services import cotizar, expirar_transferencias, validar_factura, vender

BANCOS = ["Banco Pichincha", "Banco Guayaquil", "Produbanco", "Banco del Pacífico", "Banco Internacional",
          "Banco Bolivariano", "Banco del Austro", "Cooperativa JEP", "Otra cooperativa o banco"]


def _en_venta():
    return [resumir(x) for x in get_db().eventos.find({"estado": "publicado", "fecha": {"$gt": ahora()}}).sort("fecha", 1)]


def _token(request):
    """Identifica el carrito de este navegador para apartar asientos."""
    if "td_token" not in request.session:
        request.session["td_token"] = secrets.token_hex(12)
    return request.session["td_token"]


def _segundos(carrito):
    try:
        fin = datetime.fromisoformat(carrito["expira"])
    except (KeyError, TypeError, ValueError):
        return 0
    return max(0, int((fin - ahora()).total_seconds()))


def _ctx(request, **extra):
    return {"cliente": cliente_actual(request), "categorias": CATEGORIAS, **extra}


def inicio(request):
    q = request.GET.get("q", "").strip()
    categoria = request.GET.get("categoria", "")
    ciudad = request.GET.get("ciudad", "")
    eventos = _en_venta()
    abiertos = [e for e in eventos if e["venta_abierta"]]
    carrusel = sorted([e for e in abiertos if e.get("imagen_id")], key=lambda e: -e["vendidas_total"])[:4]
    destacados = sorted(abiertos, key=lambda e: -e["ocupacion"])[:4]
    filtrados = eventos
    if categoria:
        filtrados = [e for e in filtrados if e["categoria"] == categoria]
    if ciudad:
        filtrados = [e for e in filtrados if e.get("ciudad") == ciudad]
    if q:
        patron = re.compile(re.escape(q), re.I)
        filtrados = [e for e in filtrados if patron.search(e["nombre"]) or patron.search(e["recinto"]) or patron.search(e.get("organizador", ""))]
    return render(request, "tienda/inicio.html", _ctx(request, eventos=filtrados, carrusel=carrusel, destacados=destacados,
                                                       categoria=categoria, q=q, buscando=bool(q or categoria or ciudad),
                                                       ciudad=ciudad, ciudades=sorted({e.get("ciudad") for e in eventos if e.get("ciudad")}),
                                                       total=len(eventos)))


def evento(request, codigo):
    ev = get_db().eventos.find_one({"codigo": codigo, "estado": {"$in": ["publicado", "cancelado"]}})
    if not ev:
        messages.error(request, "Ese evento ya no está disponible.")
        return redirect("tienda:inicio")
    resumir(ev)
    token = _token(request)
    carrito = request.session.get("carrito") or {}
    previa = carrito.get("asientos", {}) if carrito.get("evento") == codigo and _segundos(carrito) else {}
    plano = asientos.plano(ev, token)
    for l in ev["localidades"]:
        plano[l["codigo"]]["disponibles"] = l["disponibles"]
    mapa = {"tipo": plano_de(ev), "recinto": ev["recinto"], "abierta": ev["venta_abierta"],
            "max": settings.REGLAS["max_entradas_compra"], "localidades": plano, "previa": previa, "ya_tiene": 0,
            "orden": [l["codigo"] for l in sorted(ev["localidades"], key=lambda l: -l["precio_c"])]}
    cliente = cliente_actual(request)
    if cliente:
        db = get_db()
        ya = db.tickets.count_documents({"cliente_id": cliente["_id"], "evento_id": ev["_id"], "estado": {"$in": ["valido", "usado"]}})
        ya += sum(v["cantidad"] for v in db.ventas.find({"cliente_id": cliente["_id"], "evento_id": ev["_id"], "estado": "pendiente"}))
        mapa["ya_tiene"] = ya
        mapa["max"] = max(0, min(mapa["max"], settings.REGLAS["max_entradas_cliente"] - ya))
    return render(request, "tienda/evento.html", _ctx(request, evento=ev, mapa=mapa))


def _seleccion(post, ev):
    """Asientos elegidos en el mapa: {localidad: [números]}."""
    sel = {}
    for l in ev["localidades"]:
        nums = []
        for x in (post.get(f"asientos_{l['codigo']}") or "").split(","):
            if x.strip().isdigit():
                nums.append(int(x))
        if nums:
            sel[l["codigo"]] = sorted(set(nums))
    return sel


@require_POST
def agregar(request, codigo):
    """Aparta los asientos elegidos por 10 minutos y lleva al pago."""
    ev = get_db().eventos.find_one({"codigo": codigo})
    if not ev:
        return redirect("tienda:inicio")
    seleccion = _seleccion(request.POST, ev)
    items = {k: len(v) for k, v in seleccion.items()}
    try:
        cotizar(ev, items)
        expira = asientos.bloquear(ev, seleccion, _token(request))
    except ReglaNegocioError as exc:
        messages.error(request, exc.mensaje)
        return redirect("tienda:evento", codigo=codigo)
    request.session["carrito"] = {"evento": codigo, "items": items, "asientos": seleccion, "expira": expira.isoformat()}
    if not cliente_actual(request):
        messages.info(request, f"Apartamos tus asientos por {asientos.MINUTOS_BLOQUEO} minutos. Inicia sesión o crea tu cuenta para terminar la compra.")
    return redirect("tienda:pago")


def _vencido(request, ev):
    asientos.liberar_bloqueo(request.session.get("td_token"))
    request.session.pop("carrito", None)
    messages.error(request, f"Se acabaron los {asientos.MINUTOS_BLOQUEO} minutos para completar la compra y tus asientos "
                            "se liberaron. Vuelve a elegirlos.")
    return redirect("tienda:evento", codigo=ev["codigo"]) if ev else redirect("tienda:inicio")


@requiere_cliente
def pago(request):
    carrito = request.session.get("carrito")
    ev = get_db().eventos.find_one({"codigo": (carrito or {}).get("evento")}) if carrito else None
    if not ev:
        messages.info(request, "Elige primero tus entradas.")
        return redirect("tienda:inicio")
    resumir(ev)
    if not _segundos(carrito):
        return _vencido(request, ev)
    errores = {}
    try:
        cot = cotizar(ev, carrito["items"], request.cliente["_id"])
    except ReglaNegocioError as exc:
        messages.error(request, exc.mensaje)
        return redirect("tienda:evento", codigo=ev["codigo"])
    aforos = {l["codigo"]: l["aforo"] for l in ev["localidades"]}
    for l in cot["lineas"]:
        l["asientos_txt"] = [asientos.etiqueta(n, aforos[l["localidad"]]) for n in carrito.get("asientos", {}).get(l["localidad"], [])]
    factura = {"tipo": request.POST.get("f_tipo", "cliente"), "tipo_id": request.POST.get("f_tipo_id", "Cédula"),
               **{k: request.POST.get(f"f_{k}", "") for k in ("identificacion", "razon_social", "direccion", "email", "telefono")}}
    if factura["tipo"] == "cliente":
        factura["direccion"] = request.POST.get("f_direccion_cliente", "")
    if request.method == "POST":
        errores.update(validar_factura(factura))
        if not request.POST.get("acepto"):
            errores["acepto"] = "Para comprar debes aceptar los términos y condiciones."
        elif errores:
            errores["pago"] = "Revisa los datos de la factura."
        else:
            try:
                metodo = request.POST.get("metodo", "tarjeta")
                datos = {"numero": request.POST.get("tarjeta_numero"), "vencimiento": request.POST.get("tarjeta_vence"),
                         "cvv": request.POST.get("tarjeta_cvv"), "referencia": request.POST.get("referencia"),
                         "banco_origen": request.POST.get("banco_origen")}
                archivo = request.FILES.get("comprobante")
                if metodo == "transferencia" and archivo:
                    datos["comprobante_id"] = guardar_imagen(archivo.read(), archivo.content_type, archivo.name,
                                                             request.cliente["email"])
                venta = vender(ev["_id"], carrito["items"], request.cliente["_id"], metodo, datos,
                               "tienda-online", canal="online", asientos_elegidos=carrito.get("asientos"),
                               factura=factura)
                asientos.liberar_bloqueo(request.session.get("td_token"))
                request.session.pop("carrito", None)
                return redirect("tienda:compra", token=venta["token"])
            except ReglaNegocioError as exc:
                errores["pago"] = exc.mensaje
    return render(request, "tienda/pago.html", _ctx(request, evento=ev, cot=cot, v=request.POST, errores=errores,
                                                     transferencia=settings.PAGO_TRANSFERENCIA, bancos=BANCOS,
                                                     segundos=_segundos(carrito), factura=factura))


def compra(request, token):
    expirar_transferencias()
    db = get_db()
    venta = db.ventas.find_one({"token": token})
    if not venta:
        return redirect("tienda:inicio")
    ev = db.eventos.find_one({"_id": venta["evento_id"]})
    return render(request, "tienda/compra.html", _ctx(request, venta=venta, evento=resumir(ev),
                                                       titular=db.clientes.find_one({"_id": venta["cliente_id"]}),
                                                       tickets=list(db.tickets.find({"venta_id": venta["_id"]}))))


@requiere_cliente
def mis_entradas(request):
    expirar_transferencias()
    db = get_db()
    ventas = list(db.ventas.find({"cliente_id": request.cliente["_id"], "$or": [
        {"estado": {"$in": ["pagada", "reembolsada", "pendiente"]}},
        {"estado": "rechazada", "verificacion": {"$exists": True}}]}).sort("fecha", -1))
    eventos = {e["_id"]: resumir(e) for e in db.eventos.find({"_id": {"$in": [v["evento_id"] for v in ventas]}})}
    sols = {s["venta_id"]: s for s in db.solicitudes.find({"cliente_id": request.cliente["_id"], "tipo": "reembolso"})}
    horas = settings.REGLAS["devolucion_horas_compra"]
    momento = ahora()
    for v in ventas:
        v["evento"] = eventos.get(v["evento_id"])
        v["limite_devolucion"] = v.get("fecha_pago", v["fecha"]) + timedelta(hours=horas)
        v["puede_devolver"] = (v["estado"] == "pagada" and v["_id"] not in sols and
                               (momento <= v["limite_devolucion"] or v["evento"]["estado"] == "cancelado"))
        v["solicitud"] = sols.get(v["_id"])
    proximas = [v for v in ventas if v["evento"]["fecha"] >= momento]
    pasadas = [v for v in ventas if v["evento"]["fecha"] < momento]
    return render(request, "tienda/mis_entradas.html", _ctx(request, proximas=proximas, pasadas=pasadas))


@require_POST
@requiere_cliente
def solicitar_devolucion(request, codigo):
    venta = get_db().ventas.find_one({"codigo": codigo, "cliente_id": request.cliente["_id"]})
    if venta:
        limite = venta["fecha"] + timedelta(hours=settings.REGLAS["devolucion_horas_compra"])
        if ahora() > limite:
            messages.error(request, "El plazo de devolución de 24 horas ya venció. Según los términos aceptados, esta compra no es reembolsable.")
        else:
            try:
                s = crear_solicitud(request.cliente["_id"], "reembolso", "Solicitud de devolución",
                                    request.POST.get("motivo", "").strip() or "El cliente pidió la devolución desde Mis entradas.",
                                    "tienda-online", codigo, "alta")
                messages.success(request, f"Recibimos tu solicitud {s['codigo']}. Te responderemos por correo en menos de 24 horas.")
            except ReglaNegocioError as exc:
                messages.error(request, exc.mensaje)
    return redirect("tienda:mis_entradas")


@requiere_cliente
def ayuda(request):
    if request.method == "POST":
        try:
            s = crear_solicitud(request.cliente["_id"], request.POST.get("tipo", "consulta"), request.POST.get("asunto", ""),
                                request.POST.get("detalle", ""), "tienda-online", request.POST.get("venta", ""), "media")
            messages.success(request, f"Mensaje enviado ({s['codigo']}). Te responderemos por correo.")
            return redirect("tienda:mis_entradas")
        except ReglaNegocioError as exc:
            messages.error(request, exc.mensaje)
    ventas = list(get_db().ventas.find({"cliente_id": request.cliente["_id"], "estado": "pagada"}).sort("fecha", -1).limit(20))
    return render(request, "tienda/ayuda.html", _ctx(request, ventas=ventas, v=request.POST))


# ---- Cuenta del cliente ------------------------------------------------------------

def _siguiente(request):
    destino = request.POST.get("next") or request.GET.get("next") or "/"
    return destino if destino.startswith("/") and not destino.startswith("//") else "/"


def ingresar(request):
    if cliente_actual(request):
        return redirect(_siguiente(request))
    error = None
    if request.method == "POST":
        try:
            c = autenticar(request.POST.get("identificador"), request.POST.get("password"))
            iniciar_sesion(request, c)
            messages.success(request, f"¡Hola, {c['nombres'].split()[0]}!")
            return redirect(_siguiente(request))
        except ReglaNegocioError as exc:
            error = exc.mensaje
    return render(request, "tienda/ingresar.html", _ctx(request, error=error, next=_siguiente(request)))


def registro(request):
    errores = {}
    if request.method == "POST":
        if not request.POST.get("acepto"):
            errores["acepto"] = "Debes aceptar los términos y condiciones."
        else:
            datos = {k: request.POST.get(k, "") for k in ("cedula", "nombres", "apellidos", "email", "telefono")}
            try:
                c = registrar(datos, request.POST.get("password"), request.POST.get("confirmacion"))
                iniciar_sesion(request, c)
                correo.bienvenida(c)
                messages.success(request, f"¡Bienvenido a TicketDrams, {c['nombres'].split()[0]}! Tu cuenta está lista.")
                return redirect(_siguiente(request))
            except ReglaNegocioError as exc:
                errores = exc.regla if isinstance(exc.regla, dict) else {"general": exc.mensaje}
    return render(request, "tienda/registro.html", _ctx(request, errores=errores, v=request.POST, next=_siguiente(request)))


def salir(request):
    request.session.pop(SESION, None)
    request.session.pop("carrito", None)
    return redirect("tienda:inicio")


def terminos(request):
    return render(request, "tienda/terminos.html", _ctx(request))


def recuperar(request):
    enviado = False
    if request.method == "POST":
        sitio = request.build_absolute_uri("/").rstrip("/")
        solicitar_recuperacion(request.POST.get("email"), sitio)
        enviado = True
    return render(request, "tienda/recuperar.html", _ctx(request, enviado=enviado, email=request.POST.get("email", "")))


def restablecer_clave(request, token):
    cliente = cliente_por_token(token)
    errores = {}
    if cliente and request.method == "POST":
        try:
            c = restablecer(token, request.POST.get("password"), request.POST.get("confirmacion"))
            iniciar_sesion(request, c)
            messages.success(request, "¡Listo! Cambiaste tu contraseña y ya iniciaste sesión.")
            return redirect("tienda:mis_entradas")
        except ReglaNegocioError as exc:
            errores = exc.regla if isinstance(exc.regla, dict) else {"general": exc.mensaje}
    return render(request, "tienda/restablecer.html", _ctx(request, valido=bool(cliente), errores=errores,
                                                            nombre=cliente["nombres"].split()[0] if cliente else ""))


def calendario(request, token):
    """Archivo .ics para agregar el evento al calendario del celular (Google, Apple, Outlook)."""
    from django.http import HttpResponse

    db = get_db()
    venta = db.ventas.find_one({"token": token, "estado": "pagada"})
    if not venta:
        return redirect("tienda:inicio")
    ev = db.eventos.find_one({"_id": venta["evento_id"]})
    utc = lambda d: (d - (d.utcoffset() or timedelta(0))).strftime("%Y%m%dT%H%M%SZ") if d.tzinfo else d.strftime("%Y%m%dT%H%M%S")
    inicio, fin = ev["fecha"], ev["fecha"] + timedelta(hours=3)
    limpio = lambda t: str(t).replace(",", "\\,").replace(";", "\;").replace("\n", " ")
    asientos_txt = ", ".join(f"{l['nombre']}: {', '.join(l.get('asientos_txt') or [])}" for l in venta["items"])
    ics = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//TicketDrams//Entradas//ES", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "BEGIN:VEVENT", f"UID:{venta['codigo']}@ticketdrams.ec", f"DTSTAMP:{utc(ahora())}",
        f"DTSTART:{utc(inicio)}", f"DTEND:{utc(fin)}", f"SUMMARY:{limpio(ev['nombre'])}",
        f"LOCATION:{limpio(ev['recinto'] + ', ' + ev['ciudad'])}",
        f"DESCRIPTION:{limpio('Compra ' + venta['codigo'] + ' · ' + asientos_txt + ' · Lleva tus QR: ' + settings.SITIO_URL + '/compra/' + token + '/')}",
        "BEGIN:VALARM", "TRIGGER:-PT3H", "ACTION:DISPLAY", f"DESCRIPTION:{limpio(ev['nombre'])} empieza en 3 horas", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR", ""])
    resp = HttpResponse(ics, content_type="text/calendar; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{ev["codigo"]}.ics"'
    return resp
