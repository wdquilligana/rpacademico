"""Genera docs/modelo_datos.svg: colecciones de MongoDB, identificadores y relaciones.

Uso: python docs/generar_modelo_datos.py
"""
from pathlib import Path

W, H = 1560, 1010
ROW, BW = 21, 330
out = []


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;")


COLECCIONES = {
    "usuarios": (40, 60, "Seguridad · admin y organizadores", [
        ("_id", "ObjectId", "PK"), ("username", "string", "UQ"), ("nombre / empresa", "string", ""),
        ("rol", "admin | organizador", ""), ("password", "hash PBKDF2", ""), ("activo", "bool", "")]),
    "eventos": (430, 60, "Módulo Eventos (inventario)", [
        ("_id", "ObjectId", "PK"), ("codigo", "EVT-0001", "UQ"), ("organizador_id", "ObjectId → usuarios", "FK"),
        ("imagen_id", "ObjectId → imagenes", "FK"), ("nombre / categoria", "string", ""), ("recinto / ciudad / fecha", "string / datetime", ""),
        ("estado", "borrador → publicado → …", ""), ("localidades[ ]", "codigo, nombre, aforo,", "EMB"),
        ("", "precio_c, precio_min_c,", ""), ("", "vendidas, disponibles", "")]),
    "imagenes": (40, 300, "Afiches y comprobantes", [
        ("_id", "ObjectId", "PK"), ("contenido", "Binary (JPG/PNG)", ""), ("mime / nombre / bytes", "string / int", "")]),
    "clientes": (40, 470, "Módulo Clientes (CRM)", [
        ("_id", "ObjectId", "PK"), ("codigo", "CLI-00001", "UQ"), ("cedula", "string(10)", "UQ"), ("email", "string", "UQ"),
        ("nombres / apellidos", "string", ""), ("password", "hash PBKDF2", ""), ("recuperacion", "{hash, vence}", "EMB"),
        ("canal_registro", "tienda | taquilla", "")]),
    "ventas": (430, 370, "Módulo Ventas y pagos (TPS)", [
        ("_id", "ObjectId", "PK"), ("codigo", "V-000001", "UQ"), ("evento_id", "ObjectId → eventos", "FK"),
        ("cliente_id", "ObjectId → clientes", "FK"), ("items[ ]", "localidad, cantidad, precio_c", "EMB"),
        ("subtotal_c / cargo_c / total_c", "int (centavos)", ""), ("metodo / canal", "tarjeta | transferencia …", ""),
        ("pago", "{referencia, comprobante_id…}", "EMB"), ("estado", "pendiente | pagada | …", ""),
        ("vence", "datetime (reserva 24 h)", ""), ("transaccion", "TX-… → transacciones", "FK")]),
    "tickets": (820, 60, "Entradas con QR", [
        ("_id", "ObjectId", "PK"), ("codigo", "TD-XXXX-XXXX (QR)", "UQ"), ("venta_id", "ObjectId → ventas", "FK"),
        ("evento_id", "ObjectId → eventos", "FK"), ("cliente_id", "ObjectId → clientes", "FK"), ("localidad / precio_c", "string / int", ""),
        ("estado", "valido | usado | anulado", ""), ("fecha_uso / validado_por", "datetime / username", "")]),
    "transacciones": (820, 340, "Libro de transacciones (auditoría)", [
        ("_id", "ObjectId", "PK"), ("codigo", "TX-000001", "UQ"), ("tipo", "VENTA | RESERVA | REEMBOLSO …", ""),
        ("modulo_origen", "ventas | eventos | acceso", ""), ("venta_id", "ObjectId → ventas", "FK"),
        ("evento_id", "ObjectId → eventos", "FK"), ("cliente_id", "ObjectId → clientes", "FK"), ("monto_c / cantidad", "int", ""),
        ("estado / error", "aplicada | rechazada", ""), ("usuario / fecha", "username / datetime", "")]),
    "solicitudes": (430, 680, "Atención al cliente", [
        ("_id", "ObjectId", "PK"), ("codigo", "SOL-0001", "UQ"), ("cliente_id", "ObjectId → clientes", "FK"),
        ("venta_id", "ObjectId → ventas", "FK"), ("tipo / estado", "devolucion | consulta …", ""), ("mensajes[ ]", "autor, texto, fecha", "EMB")]),
    "correos": (820, 640, "Notificaciones", [
        ("_id", "ObjectId", "PK"), ("cliente_id", "ObjectId → clientes", "FK"), ("venta_id", "ObjectId → ventas", "FK"),
        ("tipo", "tickets | transferencia …", ""), ("para / asunto / html", "string", ""), ("estado", "enviado | fallido", "")]),
    "decisiones": (1200, 60, "Gerencia · DSS de precios", [
        ("_id", "ObjectId", "PK"), ("evento_id", "ObjectId → eventos", "FK"), ("localidad", "codigo de localidad", ""),
        ("supuestos", "{elasticidad, ajuste, ocup.}", "EMB"), ("datos", "{ritmo, días, disponibles}", "EMB"),
        ("recomendada", "{estrategia, precio, ingreso}", "EMB"), ("aplicada", "bool → AJUSTE_PRECIO", ""), ("usuario / fecha", "string / datetime", "")]),
    "contadores": (1200, 330, "Códigos legibles", [("_id", "EVT | V | TX | CLI | SOL", "PK"), ("seq", "int", "")]),
}
BW_D = {"decisiones": 320, "contadores": 320}
TAGS = {"PK": ("#160F2E", "#fff"), "FK": ("#7C3AED", "#fff"), "UQ": ("#E8F6EC", "#15803D"), "EMB": ("#FEF3E2", "#B45309")}


def caja(nombre, x, y, modulo, campos):
    bw = BW_D.get(nombre, BW)
    h = 46 + ROW * len(campos) + 8
    out.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{h}" rx="10" fill="#fff" stroke="#D9D3EA" stroke-width="1.3"/>')
    out.append(f'<path d="M{x} {y + 10} a10 10 0 0 1 10 -10 h{bw - 20} a10 10 0 0 1 10 10 v32 h-{bw} z" fill="#160F2E"/>')
    out.append(f'<text x="{x + 14}" y="{y + 20}" font-size="14" font-weight="700" fill="#fff">{nombre}</text>')
    out.append(f'<text x="{x + 14}" y="{y + 36}" font-size="10.5" fill="#C4B5FD">{esc(modulo)}</text>')
    for i, (campo, tipo, tag) in enumerate(campos):
        cy = y + 46 + ROW * i + 15
        if i % 2:
            out.append(f'<rect x="{x + 1}" y="{cy - 14}" width="{bw - 2}" height="{ROW}" fill="#FAF8FE"/>')
        if tag:
            bg, fg = TAGS[tag]
            out.append(f'<rect x="{x + 10}" y="{cy - 11}" width="30" height="15" rx="4" fill="{bg}"/>')
            out.append(f'<text x="{x + 25}" y="{cy}" font-size="9" font-weight="700" fill="{fg}" text-anchor="middle">{tag}</text>')
        out.append(f'<text x="{x + 48}" y="{cy}" font-size="11.5" font-weight="{600 if tag in ("PK", "FK") else 500}" fill="#160F2E">{esc(campo)}</text>')
        out.append(f'<text x="{x + bw - 12}" y="{cy}" font-size="11" fill="#6B6488" text-anchor="end">{esc(tipo)}</text>')


def rel(puntos, etiqueta, pos, card_a, pa, card_b, pb):
    d = "M" + " L".join(f"{x} {y}" for x, y in puntos)
    out.append(f'<path d="{d}" fill="none" stroke="#7C3AED" stroke-width="1.6"/>')
    for c, (x, y) in ((card_a, pa), (card_b, pb)):
        out.append(f'<text x="{x}" y="{y}" font-size="12" font-weight="700" fill="#6D28D9" text-anchor="middle">{c}</text>')
    x, y = pos
    w = len(etiqueta) * 6.4 + 16
    out.append(f'<rect x="{x - w / 2}" y="{y - 11}" width="{w}" height="20" rx="10" fill="#F3EEFF"/>')
    out.append(f'<text x="{x}" y="{y + 3}" font-size="11" font-weight="600" fill="#4C1D95" text-anchor="middle">{esc(etiqueta)}</text>')


out.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Inter, Segoe UI, Arial, sans-serif">')
out.append(f'<rect width="{W}" height="{H}" fill="#fff"/>')
out.append('<text x="40" y="34" font-size="17" font-weight="700" fill="#160F2E">Modelo de datos · MongoDB (base ticketdrams) · cómo comparten datos los módulos</text>')
out.append('<g transform="translate(0,20)">')
# relaciones (debajo de las cajas)
rel([(370, 120), (430, 120)], "organiza", (400, 106), "1", (380, 136), "N", (420, 136))
rel([(205, 300), (205, 272), (430, 272)], "afiche", (318, 272), "1", (215, 292), "1", (420, 288))
rel([(370, 560), (430, 560)], "compra", (400, 546), "1", (380, 576), "N", (420, 576))
rel([(600, 282), (600, 370)], "se vende en", (600, 330), "1", (612, 296), "N", (612, 364))
rel([(760, 470), (790, 470), (790, 140), (820, 140)], "emite", (790, 300), "1", (772, 486), "N", (810, 134))
rel([(760, 520), (820, 520)], "registra", (790, 506), "1", (770, 536), "N", (810, 536))
rel([(600, 650), (600, 680)], "reclamo de", (665, 665), "1", (588, 664), "N", (588, 678))
rel([(760, 690), (820, 690)], "notifica", (790, 676), "1", (770, 706), "N", (810, 706))
rel([(760, 100), (790, 100), (790, 30), (1360, 30), (1360, 60)], "analiza el evento (evento_id)", (1070, 30), "1", (772, 94), "N", (1372, 54))
rel([(205, 646), (205, 900), (1000, 900), (1000, 820)], "cliente_id en tickets, transacciones y correos", (600, 900), "1", (215, 666), "N", (1012, 840))

for nombre, (x, y, modulo, campos) in COLECCIONES.items():
    caja(nombre, x, y, modulo, campos)

# nota de integración
nx, ny = 1200, 460
out.append(f'<rect x="{nx}" y="{ny}" width="320" height="300" rx="12" fill="#FAF7FF" stroke="#D9D3EA"/>')
lineas = [("Datos compartidos entre módulos", 700, 13.5), ("", 500, 11),
          ("• evento_id une Eventos, Ventas, Tickets,", 500, 11.5), ("  Transacciones y el DSS.", 500, 11.5),
          ("• cliente_id une Clientes (CRM) con sus", 500, 11.5), ("  ventas, tickets, solicitudes y correos.", 500, 11.5),
          ("• Una venta descuenta localidades[ ].disponibles", 500, 11.5), ("  y suma vendidas en eventos (inventario).", 500, 11.5),
          ("• Cada cambio deja un TX-… en transacciones", 500, 11.5), ("  con venta_id: trazabilidad completa.", 500, 11.5),
          ("• El MIS lee eventos, ventas y transacciones;", 500, 11.5), ("  el DSS guarda su decisión en decisiones y", 500, 11.5),
          ("  al aplicarla cambia el precio (AJUSTE_PRECIO).", 500, 11.5)]
for i, (t, wgt, sz) in enumerate(lineas):
    out.append(f'<text x="{nx + 18}" y="{ny + 30 + i * 19}" font-size="{sz}" font-weight="{wgt}" fill="#160F2E">{esc(t)}</text>')
out.append("</g>")

ly = H - 28
lx = 40
for tag, txt in (("PK", "Identificador (_id)"), ("FK", "Referencia a otra colección"), ("UQ", "Índice único"), ("EMB", "Documento embebido")):
    bg, fg = TAGS[tag]
    out.append(f'<rect x="{lx}" y="{ly - 11}" width="30" height="15" rx="4" fill="{bg}"/>')
    out.append(f'<text x="{lx + 15}" y="{ly}" font-size="9" font-weight="700" fill="{fg}" text-anchor="middle">{tag}</text>')
    out.append(f'<text x="{lx + 38}" y="{ly}" font-size="12" fill="#4B4766">{txt}</text>')
    lx += 210
out.append(f'<text x="{lx}" y="{ly}" font-size="12" fill="#4B4766">Montos en centavos (int) · 1 — N = uno a muchos</text>')
out.append("</svg>")
Path(__file__).with_name("modelo_datos.svg").write_text("\n".join(out), encoding="utf-8")
print("Generado docs/modelo_datos.svg")
