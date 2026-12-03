"""Módulo Ventas y pagos (TPS central de TicketDrams).

Venta: valida reglas → reserva cupos de forma atómica en el inventario del
evento → procesa el pago → si se aprueba emite los tickets con código QR;
si se rechaza libera los cupos y deja la venta rechazada como evidencia.
Transferencia online: la venta queda "pendiente" con los cupos reservados
hasta que un administrador verifica el depósito en la cuenta recaudadora
(se confirman → se emiten los tickets; se rechazan o vencen → vuelven los cupos).
Reembolso: anula los tickets y devuelve los cupos al inventario.
Control de acceso: marca el ticket como usado en la puerta del evento.
"""
from datetime import datetime, timedelta

from django.conf import settings
from pymongo import ReturnDocument

from core import correo
from core.db import get_db, siguiente_codigo
from core.ledger import registrar, registrar_rechazo
from core.utils import ReglaNegocioError, ahora, cedula_valida, codigo_aleatorio, formato_dinero, oid, tarjeta_valida
from eventos import asientos
from eventos.services import resumir

METODOS = {"tarjeta": "Tarjeta de crédito o débito", "transferencia": "Transferencia bancaria", "efectivo": "Efectivo"}


# ---- Pasarela de pago simulada ------------------------------------------------------

def procesar_pago(metodo, datos, total_c, canal, momento):
    """Simula la pasarela de pago. Devuelve el resultado; nunca guarda el número completo de la tarjeta."""
    datos = datos or {}
    if metodo == "tarjeta":
        numero = "".join(c for c in str(datos.get("numero", "")) if c.isdigit())
        if not tarjeta_valida(numero):
            return {"aprobado": False, "mensaje": "El número de tarjeta no es válido. Revisa los dígitos."}
        try:
            mes, anio = str(datos.get("vencimiento", "")).replace(" ", "").split("/")
            vence = datetime(2000 + int(anio), int(mes), 1)
        except (ValueError, TypeError):
            return {"aprobado": False, "mensaje": "La fecha de vencimiento debe tener el formato MM/AA."}
        if (vence.year, vence.month) < (momento.year, momento.month):
            return {"aprobado": False, "mensaje": "La tarjeta está vencida."}
        cvv = str(datos.get("cvv", ""))
        if not (cvv.isdigit() and len(cvv) in (3, 4)):
            return {"aprobado": False, "mensaje": "El código de seguridad (CVV) debe tener 3 o 4 dígitos."}
        marca = {"4": "Visa", "5": "Mastercard", "3": "American Express"}.get(numero[0], "Tarjeta")
        base = {"marca": marca, "ultimos4": numero[-4:]}
        if numero.endswith("0002"):
            return {**base, "aprobado": False, "mensaje": "Pago rechazado por el banco: fondos insuficientes."}
        if numero.endswith("0010"):
            return {**base, "aprobado": False, "mensaje": "Pago rechazado: la tarjeta está bloqueada por el banco emisor."}
        return {**base, "aprobado": True, "autorizacion": codigo_aleatorio(1, 6), "mensaje": "Pago aprobado"}
    if metodo == "transferencia":
        ref = str(datos.get("referencia", "")).strip()
        if not (ref.isdigit() and 6 <= len(ref) <= 20):
            return {"aprobado": False, "mensaje": "El número de comprobante de la transferencia debe tener entre 6 y 20 dígitos."}
        if get_db().ventas.find_one({"metodo": "transferencia", "pago.referencia": ref,
                                     "estado": {"$in": ["pendiente", "pagada", "reembolsada"]}}):
            return {"aprobado": False, "referencia": ref,
                    "mensaje": "Ese número de comprobante ya fue usado en otra compra. Revisa el número de tu transferencia."}
        base = {"referencia": ref, "banco_origen": str(datos.get("banco_origen", "")).strip()[:60],
                "comprobante_id": datos.get("comprobante_id")}
        if canal == "online":  # el dinero se verifica en la cuenta recaudadora antes de emitir los tickets
            return {**base, "aprobado": True, "pendiente": True, "mensaje": "Transferencia registrada, pendiente de verificación"}
        return {**base, "aprobado": True, "autorizacion": f"TRF-{ref[-6:]}", "mensaje": "Transferencia verificada en taquilla"}
    if metodo == "efectivo":
        if canal != "taquilla":
            return {"aprobado": False, "mensaje": "El pago en efectivo solo está disponible en taquilla."}
        recibido = int(datos.get("recibido_c") or 0)
        if recibido < total_c:
            return {"aprobado": False, "mensaje": f"El efectivo recibido no cubre el total de {formato_dinero(total_c)}."}
        return {"aprobado": True, "recibido_c": recibido, "cambio_c": recibido - total_c,
                "autorizacion": "EFECTIVO", "mensaje": "Pago en efectivo recibido"}
    return {"aprobado": False, "mensaje": "Selecciona un método de pago."}


def _loc(evento, codigo):
    return next(l for l in evento["localidades"] if l["codigo"] == codigo)


# ---- Datos de facturación ------------------------------------------------------------
# El cliente elige a nombre de quién va la factura: a su nombre (por defecto),
# otra persona o empresa (cédula, RUC o pasaporte) o consumidor final.

def ruc_valido(ruc):
    ruc = (ruc or "").strip()
    if not (ruc.isdigit() and len(ruc) == 13 and ruc.endswith("001")):
        return False
    prov, tercero = int(ruc[:2]), int(ruc[2])
    if not (1 <= prov <= 24 or prov == 30):
        return False
    if tercero < 6:
        return cedula_valida(ruc[:10])
    return tercero in (6, 9)


def factura_de(datos, cliente):
    datos = datos or {}
    tipo = datos.get("tipo", "cliente")
    if tipo == "consumidor_final":
        return {"tipo": "consumidor_final", "tipo_id": "Consumidor final", "identificacion": "9999999999999",
                "razon_social": "CONSUMIDOR FINAL", "email": cliente.get("email")}
    if tipo == "otro":
        return {"tipo": "otro", **{k: (datos.get(k) or "").strip() for k in
                                   ("tipo_id", "identificacion", "razon_social", "direccion", "email", "telefono")}}
    return {"tipo": "cliente", "tipo_id": "Cédula", "identificacion": cliente.get("cedula"),
            "razon_social": f"{cliente.get('nombres', '')} {cliente.get('apellidos', '')}".strip(),
            "direccion": (datos.get("direccion") or cliente.get("direccion") or "").strip(),
            "email": cliente.get("email"), "telefono": cliente.get("telefono")}


def validar_factura(datos):
    """Errores por campo de los datos de facturación (vacío si están bien)."""
    errores = {}
    if (datos or {}).get("tipo") != "otro":
        return errores
    tid, num = datos.get("tipo_id"), (datos.get("identificacion") or "").strip()
    if tid == "Cédula" and not cedula_valida(num):
        errores["f_identificacion"] = "La cédula no es válida (10 dígitos)."
    elif tid == "RUC" and not ruc_valido(num):
        errores["f_identificacion"] = "El RUC no es válido (13 dígitos y termina en 001)."
    elif tid == "Pasaporte" and not (5 <= len(num) <= 20):
        errores["f_identificacion"] = "Escribe el número de pasaporte."
    if len((datos.get("razon_social") or "").strip()) < 3:
        errores["f_razon_social"] = "Escribe el nombre o la razón social."
    if len((datos.get("direccion") or "").strip()) < 5:
        errores["f_direccion"] = "Escribe la dirección."
    email = (datos.get("email") or "").strip()
    if "@" not in email or "." not in email.split("@")[-1]:
        errores["f_email"] = "Escribe un correo válido para enviar la factura."
    return errores


# ---- Cotización y reglas ------------------------------------------------------------

def cotizar(evento, items, cliente_id=None, momento=None):
    """Valida las reglas de venta y calcula los importes. `items` = {codigo_localidad: cantidad}."""
    reglas = settings.REGLAS
    momento = momento or ahora()
    resumir(evento, momento)
    if evento["estado"] != "publicado":
        raise ReglaNegocioError("Este evento no está a la venta.")
    if momento >= evento["fecha"] - timedelta(hours=reglas["cierre_venta_horas"]):
        raise ReglaNegocioError(f"La venta se cerró {reglas['cierre_venta_horas']} horas antes del inicio del evento.")
    items = {k: int(v) for k, v in items.items() if int(v or 0) > 0}
    if not items:
        raise ReglaNegocioError("Selecciona al menos una entrada.")
    cantidad = sum(items.values())
    if cantidad > reglas["max_entradas_compra"]:
        raise ReglaNegocioError(f"Puedes comprar máximo {reglas['max_entradas_compra']} entradas por persona para cada evento.")
    lineas = []
    for codigo, n in items.items():
        loc = next((l for l in evento["localidades"] if l["codigo"] == codigo), None)
        if not loc:
            raise ReglaNegocioError("La localidad seleccionada no existe.")
        if loc["disponibles"] < n:
            raise ReglaNegocioError(f"Solo quedan {loc['disponibles']} entradas en {loc['nombre']}.")
        lineas.append({"localidad": codigo, "nombre": loc["nombre"], "cantidad": n,
                       "precio_c": loc["precio_c"], "importe_c": loc["precio_c"] * n})
    if cliente_id:
        db = get_db()
        previas = db.tickets.count_documents({"cliente_id": oid(cliente_id), "evento_id": evento["_id"],
                                              "estado": {"$in": ["valido", "usado"]}})
        previas += sum(v["cantidad"] for v in db.ventas.find({"cliente_id": oid(cliente_id), "evento_id": evento["_id"],
                                                              "estado": "pendiente"}, {"cantidad": 1}))
        if previas + cantidad > reglas["max_entradas_cliente"]:
            quedan = max(0, reglas["max_entradas_cliente"] - previas)
            raise ReglaNegocioError(
                f"Ya tienes {previas} entradas para este evento y el máximo es {reglas['max_entradas_cliente']} por persona: "
                + (f"solo puedes comprar {quedan} más." if quedan else "ya no puedes comprar más para este evento."))
    subtotal = sum(l["importe_c"] for l in lineas)
    cargo = round(subtotal * reglas["cargo_servicio_pct"] / 100)
    return {"lineas": lineas, "cantidad": cantidad, "subtotal_c": subtotal, "cargo_c": cargo, "total_c": subtotal + cargo}


# ---- Transacciones -----------------------------------------------------------------

def _indice(evento_id, codigo):
    ev = get_db().eventos.find_one({"_id": evento_id}, {"localidades.codigo": 1})
    return next(i for i, l in enumerate(ev["localidades"]) if l["codigo"] == codigo)


def _reservar(evento_id, lineas):
    """Descuenta cupos y marca los asientos con una condición atómica: nunca se vende
    más del aforo ni dos veces el mismo asiento."""
    db = get_db()
    hechas = []
    for l in lineas:
        p = f"localidades.{_indice(evento_id, l['localidad'])}"
        filtro = {"_id": evento_id, f"{p}.codigo": l["localidad"], f"{p}.disponibles": {"$gte": l["cantidad"]}}
        cambio = {"$inc": {f"{p}.disponibles": -l["cantidad"], f"{p}.vendidas": l["cantidad"]}}
        if l.get("asientos"):
            filtro[f"{p}.ocupados"] = {"$nin": l["asientos"]}
            cambio["$push"] = {f"{p}.ocupados": {"$each": l["asientos"]}}
        if db.eventos.update_one(filtro, cambio).modified_count != 1:
            _liberar(evento_id, hechas)
            raise ReglaNegocioError(f"Se agotaron las entradas de {l['nombre']} o uno de los asientos elegidos "
                                    "se acaba de vender. Elige otros, por favor.", regla={"asientos": True})
        hechas.append(l)


def _liberar(evento_id, lineas):
    db = get_db()
    for l in lineas:
        p = f"localidades.{_indice(evento_id, l['localidad'])}"
        cambio = {"$inc": {f"{p}.disponibles": l["cantidad"], f"{p}.vendidas": -l["cantidad"]}}
        if l.get("asientos"):
            cambio["$pullAll"] = {f"{p}.ocupados": l["asientos"]}
        db.eventos.update_one({"_id": evento_id, f"{p}.codigo": l["localidad"]}, cambio)


def vender(evento_id, items, cliente_id, metodo, datos_pago, usuario, canal="taquilla", fecha=None,
           asientos_elegidos=None, factura=None):
    db = get_db()
    momento = fecha or ahora()
    evento = db.eventos.find_one({"_id": oid(evento_id)})
    if not evento:
        raise ReglaNegocioError("El evento no existe.")
    cliente = db.clientes.find_one({"_id": oid(cliente_id)})
    if not cliente:
        raise ReglaNegocioError("Selecciona o registra al cliente.")
    cot = cotizar(evento, items, cliente["_id"], momento)

    for intento in range(3):  # si alguien gana un asiento asignado automáticamente, se reasigna
        for l in cot["lineas"]:
            l["asientos"] = asientos.asignar(evento, l["localidad"], l["cantidad"],
                                             (asientos_elegidos or {}).get(l["localidad"]))
            l["asientos_txt"] = [asientos.etiqueta(n, _loc(evento, l["localidad"])["aforo"]) for n in l["asientos"]]
        try:
            _reservar(evento["_id"], cot["lineas"])
            break
        except ReglaNegocioError:
            if asientos_elegidos or intento == 2:
                raise
            evento = db.eventos.find_one({"_id": evento["_id"]})
    pago = procesar_pago(metodo, datos_pago, cot["total_c"], canal, momento)
    venta = {
        "codigo": siguiente_codigo("V", 6),
        "token": codigo_aleatorio(3, 5),
        "evento_id": evento["_id"],
        "evento_nombre": evento["nombre"],
        "evento_fecha": evento["fecha"],
        "cliente_id": cliente["_id"],
        "items": cot["lineas"],
        "cantidad": cot["cantidad"],
        "subtotal_c": cot["subtotal_c"],
        "cargo_c": cot["cargo_c"],
        "total_c": cot["total_c"],
        "canal": canal,
        "metodo": metodo,
        "pago": {k: v for k, v in pago.items() if k != "aprobado"},
        "factura": factura_de(factura, cliente),
        "fecha": momento,
        "usuario": usuario,
        "tickets": [],
    }
    refs = {"evento_id": evento["_id"], "cliente_id": cliente["_id"], "cantidad": cot["cantidad"], "canal": canal,
            "fecha": momento}
    if not pago["aprobado"]:
        _liberar(evento["_id"], cot["lineas"])  # el inventario vuelve a como estaba
        venta["estado"] = "rechazada"
        venta["_id"] = db.ventas.insert_one(venta).inserted_id
        registrar_rechazo("VENTA", cot["total_c"], usuario, pago["mensaje"], venta_id=venta["_id"],
                          descripcion=f"Intento de compra {venta['codigo']} · {evento['nombre']}", **refs)
        raise ReglaNegocioError(pago["mensaje"], regla={"venta": venta})

    if pago.get("pendiente"):
        horas = settings.REGLAS["transferencia_horas"]
        venta["estado"] = "pendiente"
        venta["vence"] = min(momento + timedelta(hours=horas), evento["fecha"])
        venta["_id"] = db.ventas.insert_one(venta).inserted_id
        tx = registrar("RESERVA", 0, usuario, venta_id=venta["_id"],
                       descripcion=f"Reserva {venta['codigo']}: {cot['cantidad']} cupo(s) de {evento['nombre']} retenidos "
                                   f"hasta verificar la transferencia {pago['referencia']} por {formato_dinero(cot['total_c'])}",
                       **refs)
        db.ventas.update_one({"_id": venta["_id"]}, {"$set": {"transaccion_reserva": tx["codigo"]}})
        correo.transferencia_pendiente(venta)
        return venta

    venta["estado"] = "pagada"
    venta["_id"] = db.ventas.insert_one(venta).inserted_id
    _emitir(venta, evento, usuario, momento)
    correo.tickets_emitidos(venta)
    return venta


def _emitir(venta, evento, usuario, momento):
    """Emite los tickets con QR de una venta pagada y registra la transacción VENTA."""
    db = get_db()
    tickets = []
    for l in venta["items"]:
        nums = l.get("asientos") or [None] * l["cantidad"]
        txts = l.get("asientos_txt") or [None] * l["cantidad"]
        for n, txt in zip(nums, txts):
            tickets.append({
                "codigo": f"TD-{codigo_aleatorio(2, 4)}",
                "venta_id": venta["_id"], "evento_id": evento["_id"], "cliente_id": venta["cliente_id"],
                "localidad": l["localidad"], "localidad_nombre": l["nombre"], "precio_c": l["precio_c"],
                "asiento": n, "asiento_txt": txt, "estado": "valido", "fecha_emision": momento,
            })
    db.tickets.insert_many(tickets)
    detalle = ", ".join("{} {}".format(l["cantidad"], l["nombre"]) for l in venta["items"])
    tx = registrar("VENTA", venta["total_c"], usuario, venta_id=venta["_id"], evento_id=evento["_id"],
                   cliente_id=venta["cliente_id"], cantidad=venta["cantidad"], canal=venta["canal"], fecha=momento,
                   descripcion=f"Venta {venta['codigo']}: {venta['cantidad']} entrada(s) para {evento['nombre']} ({detalle})")
    codigos = [t["codigo"] for t in tickets]
    db.ventas.update_one({"_id": venta["_id"]}, {"$set": {"tickets": codigos, "transaccion": tx["codigo"]}})
    venta.update({"tickets": codigos, "transaccion": tx["codigo"]})
    return venta


# ---- Verificación de transferencias -------------------------------------------------

def confirmar_transferencia(venta_id, usuario, fecha=None):
    """El administrador encontró el depósito en la cuenta recaudadora: se emiten los tickets."""
    db = get_db()
    momento = fecha or ahora()
    venta = db.ventas.find_one_and_update(
        {"_id": oid(venta_id), "estado": "pendiente"},
        {"$set": {"estado": "pagada", "fecha_pago": momento, "verificacion": {"fecha": momento, "usuario": usuario}}},
        return_document=ReturnDocument.AFTER)
    if not venta:
        raise ReglaNegocioError("Esta transferencia ya fue procesada.")
    venta["pago"]["autorizacion"] = f"TRF-{venta['pago']['referencia'][-6:]}"
    db.ventas.update_one({"_id": venta["_id"]}, {"$set": {"pago.autorizacion": venta["pago"]["autorizacion"],
                                                          "pago.mensaje": "Transferencia verificada"}})
    evento = db.eventos.find_one({"_id": venta["evento_id"]})
    _emitir(venta, evento, usuario, momento)
    correo.tickets_emitidos(venta)
    return venta


def rechazar_transferencia(venta_id, usuario, motivo, fecha=None):
    """No llegó el dinero (o el comprobante no coincide): se anula la reserva y vuelven los cupos."""
    db = get_db()
    momento = fecha or ahora()
    motivo = (motivo or "").strip()
    if not motivo:
        raise ReglaNegocioError("Escribe el motivo del rechazo: se enviará al cliente.")
    venta = db.ventas.find_one_and_update(
        {"_id": oid(venta_id), "estado": "pendiente"},
        {"$set": {"estado": "rechazada", "pago.mensaje": motivo,
                  "verificacion": {"fecha": momento, "usuario": usuario, "motivo": motivo}}})
    if not venta:
        raise ReglaNegocioError("Esta transferencia ya fue procesada.")
    _liberar(venta["evento_id"], venta["items"])
    registrar_rechazo("VENTA", venta["total_c"], usuario, motivo, venta_id=venta["_id"], evento_id=venta["evento_id"],
                      cliente_id=venta["cliente_id"], cantidad=venta["cantidad"], canal=venta["canal"], fecha=momento,
                      descripcion=f"Transferencia {venta['pago']['referencia']} no verificada · reserva {venta['codigo']} "
                                  f"anulada y {venta['cantidad']} cupo(s) devueltos al inventario")
    correo.transferencia_rechazada(venta, motivo)
    return venta


def expirar_transferencias(fecha=None):
    """Anula las reservas cuyo plazo de verificación venció (se llama al abrir las pantallas)."""
    momento = fecha or ahora()
    vencidas = list(get_db().ventas.find({"estado": "pendiente", "vence": {"$lt": momento}}, {"_id": 1}))
    for v in vencidas:
        try:
            rechazar_transferencia(v["_id"], "sistema", f"no se verificó el pago dentro de las "
                                   f"{settings.REGLAS['transferencia_horas']} horas", momento)
        except ReglaNegocioError:
            pass
    return len(vencidas)


def reembolsar(venta_id, usuario, motivo, fecha=None, solicitud_id=None):
    db = get_db()
    momento = fecha or ahora()
    venta = db.ventas.find_one({"_id": oid(venta_id)})
    if not venta:
        raise ReglaNegocioError("La venta no existe.")
    if venta["estado"] != "pagada":
        raise ReglaNegocioError("Solo se pueden reembolsar ventas pagadas.")
    evento = db.eventos.find_one({"_id": venta["evento_id"]})
    horas = settings.REGLAS["devolucion_horas_compra"]
    if evento["estado"] != "cancelado":
        limite = venta.get("fecha_pago", venta["fecha"]) + timedelta(hours=horas)
        if momento > limite:
            raise ReglaNegocioError(
                f"Según los términos y condiciones no hay reembolsos: la devolución solo se acepta dentro de las "
                f"{horas} horas siguientes a la compra (venció el {limite:%d/%m/%Y a las %H:%M}) o si el evento se cancela.")
        if momento >= evento["fecha"]:
            raise ReglaNegocioError("El evento ya empezó: no se aceptan devoluciones.")
    if db.tickets.count_documents({"venta_id": venta["_id"], "estado": "usado"}):
        raise ReglaNegocioError("No se puede reembolsar: una o más entradas ya se usaron para ingresar.")
    # Transición atómica para no reembolsar dos veces
    if not db.ventas.find_one_and_update({"_id": venta["_id"], "estado": "pagada"}, {"$set": {"estado": "reembolsada"}}):
        raise ReglaNegocioError("La venta ya fue reembolsada.")
    db.tickets.update_many({"venta_id": venta["_id"], "estado": "valido"}, {"$set": {"estado": "anulado", "fecha_anulacion": momento}})
    _liberar(venta["evento_id"], venta["items"])
    tx = registrar("REEMBOLSO", -venta["total_c"], usuario, evento_id=venta["evento_id"], venta_id=venta["_id"],
                   cliente_id=venta["cliente_id"], cantidad=venta["cantidad"], fecha=momento,
                   descripcion=f"Reembolso de la venta {venta['codigo']}: se devolvieron {venta['cantidad']} cupo(s) "
                               f"al inventario. {motivo}".strip(),
                   extra={"solicitud_id": solicitud_id})
    db.ventas.update_one({"_id": venta["_id"]}, {"$set": {"reembolso": {
        "fecha": momento, "usuario": usuario, "motivo": motivo, "transaccion": tx["codigo"]}}})
    if not solicitud_id:  # si viene de una solicitud, el cliente recibe la respuesta de soporte
        correo.reembolso_aprobado(venta, tx["codigo"])
    return tx


def registrar_ingreso(codigo, usuario, fecha=None):
    """Control de acceso: valida el ticket en la puerta y lo marca como usado."""
    db = get_db()
    momento = fecha or ahora()
    codigo = (codigo or "").strip().upper()
    if not codigo.startswith("TD-"):
        codigo = "TD-" + codigo
    ticket = db.tickets.find_one({"codigo": codigo})
    if not ticket:
        raise ReglaNegocioError("Ticket no encontrado. Verifica el código impreso bajo el QR.", regla={"resultado": "invalido"})
    evento = db.eventos.find_one({"_id": ticket["evento_id"]})
    contexto = {"ticket": ticket, "evento": evento}
    refs = {"evento_id": evento["_id"], "venta_id": ticket["venta_id"], "cliente_id": ticket["cliente_id"],
            "localidad": ticket["localidad"], "cantidad": 1, "fecha": momento}
    if ticket["estado"] == "anulado":
        registrar_rechazo("CHECKIN", 0, usuario, f"Ticket {codigo} anulado por reembolso", **refs)
        raise ReglaNegocioError("Ticket ANULADO: la compra fue reembolsada. No permitir el ingreso.", regla={"resultado": "anulado", **contexto})
    if ticket["estado"] == "usado":
        registrar_rechazo("CHECKIN", 0, usuario, f"Ticket {codigo} ya usado", **refs)
        raise ReglaNegocioError(f"Ticket YA USADO el {ticket['fecha_uso']:%d/%m/%Y a las %H:%M}. Posible copia.",
                                regla={"resultado": "usado", **contexto})
    ventana = timedelta(hours=settings.REGLAS["checkin_ventana_horas"])
    if evento["estado"] == "cancelado" or not (evento["fecha"] - ventana <= momento <= evento["fecha"] + ventana):
        raise ReglaNegocioError(f"Este ticket es para {evento['nombre']} el {evento['fecha']:%d/%m/%Y %H:%M}. "
                                "El acceso abre 6 horas antes del inicio.", regla={"resultado": "fuera_de_horario", **contexto})
    db.tickets.update_one({"_id": ticket["_id"], "estado": "valido"},
                          {"$set": {"estado": "usado", "fecha_uso": momento, "validado_por": usuario}})
    registrar("CHECKIN", 0, usuario, descripcion=f"Ingreso con {codigo} · {ticket['localidad_nombre']}", **refs)
    ticket.update({"estado": "usado", "fecha_uso": momento})
    return contexto
