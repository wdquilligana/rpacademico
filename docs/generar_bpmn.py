"""Genera docs/bpmn_ticketdrams.svg: proceso de venta, verificación de pago e ingreso al evento.

Notación BPMN 2.0: carriles por responsable, tareas manuales y del sistema,
compuertas exclusivas (X), eventos de inicio/fin y rutas de excepción.
Uso: python docs/generar_bpmn.py
"""
from pathlib import Path

W, X0, TOP = 2600, 150, 56
LANES = [("Cliente", 140), ("TicketDrams ERP (sistema)", 150), ("Administrador", 230), ("Organizador · puerta del evento", 150)]
Y0, CY = {}, {}
_y = TOP
for nombre, alto in LANES:
    Y0[nombre] = _y
    CY[nombre] = _y + 70
    _y += alto
H_POOL = _y - TOP
TW, TH = 170, 64
VIOLETA, ROSA, ROJO, VERDE, AMBAR = "#7C3AED", "#DB2777", "#C62828", "#15803D", "#B45309"
out = []


def a(s):
    out.append(s)


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;")


def texto(x, y, lineas, size=12.5, weight=500, color="#160F2E", anchor="middle"):
    dy0 = -(len(lineas) - 1) * (size + 2) / 2
    a(f'<text x="{x}" y="{y + dy0}" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{anchor}" dominant-baseline="central">'
      + "".join(f'<tspan x="{x}" dy="{0 if i == 0 else size + 2}">{esc(l)}</tspan>' for i, l in enumerate(lineas)) + "</text>")


def tarea(x, y, lineas, sistema=False, excepcion=False, ancho=TW):
    fill = "#F3EEFF" if sistema else "#FFFFFF"
    stroke = ROJO if excepcion else (VIOLETA if sistema else "#160F2E")
    a(f'<rect x="{x - ancho / 2}" y="{y - TH / 2}" width="{ancho}" height="{TH}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.7"/>')
    if sistema:  # pequeño ícono de "servicio"
        a(f'<g transform="translate({x - ancho / 2 + 8},{y - TH / 2 + 7})"><rect width="13" height="10" rx="2" fill="none" stroke="{VIOLETA}" stroke-width="1.3"/><path d="M3 13h7" stroke="{VIOLETA}" stroke-width="1.3"/></g>')
    else:  # ícono de persona
        a(f'<g transform="translate({x - ancho / 2 + 9},{y - TH / 2 + 6})" fill="none" stroke="#6B6488" stroke-width="1.2"><circle cx="5" cy="4" r="3"/><path d="M0 13 q5 -7 10 0"/></g>')
    texto(x, y + 2, lineas, size=12, color="#7F1D1D" if excepcion else "#160F2E")


def compuerta(x, y, etiqueta, lado="izq"):
    r = 25
    a(f'<path d="M{x} {y - r} L{x + r} {y} L{x} {y + r} L{x - r} {y} Z" fill="#FFF8E6" stroke="{AMBAR}" stroke-width="1.7"/>')
    a(f'<path d="M{x - 8} {y - 8} L{x + 8} {y + 8} M{x + 8} {y - 8} L{x - 8} {y + 8}" stroke="{AMBAR}" stroke-width="2.3"/>')
    n = len(etiqueta)
    for i, l in enumerate(etiqueta):
        if lado == "abajo":
            a(f'<text x="{x}" y="{y + 42 + i * 13}" font-size="11.5" font-weight="600" fill="#78350F" text-anchor="middle">{esc(l)}</text>')
        elif lado == "izq":
            a(f'<text x="{x - 31}" y="{y - 30 - (n - 1 - i) * 13}" font-size="11.5" font-weight="600" fill="#78350F" text-anchor="end">{esc(l)}</text>')
        else:
            a(f'<text x="{x + 31}" y="{y - 30 - (n - 1 - i) * 13}" font-size="11.5" font-weight="600" fill="#78350F" text-anchor="start">{esc(l)}</text>')


def evento(x, y, tipo, etiqueta, arriba=False):
    if tipo == "inicio":
        a(f'<circle cx="{x}" cy="{y}" r="17" fill="#E8F6EC" stroke="{VERDE}" stroke-width="2"/>')
    else:
        a(f'<circle cx="{x}" cy="{y}" r="17" fill="#FDECEC" stroke="{ROJO}" stroke-width="4"/>')
    texto(x, y - 38 if arriba else y + 36, etiqueta, size=11, weight=600, color="#4B4766")


def flecha(puntos, etiqueta=None, pos=None, color="#3F3A5A", dash=False):
    d = "M" + " L".join(f"{px} {py}" for px, py in puntos)
    extra = ' stroke-dasharray="6 5"' if dash else ""
    marca = {"#3F3A5A": "m", ROJO: "mr", VERDE: "mv", AMBAR: "ma"}.get(color, "m")
    a(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.7" marker-end="url(#{marca})"{extra}/>')
    if etiqueta:
        px, py = pos
        w = len(etiqueta) * 6.6 + 16
        a(f'<rect x="{px - w / 2}" y="{py - 10}" width="{w}" height="20" rx="10" fill="#fff" stroke="{color}" stroke-width="1"/>')
        texto(px, py, [etiqueta], size=11, weight=700, color=color)


C, S, A, O = (n for n, _ in LANES)
A2 = CY[A] + 105  # segunda fila del carril del administrador (rutas de excepción)
H = TOP + H_POOL + 80

a(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Inter, Segoe UI, Arial, sans-serif">')
a('<defs>' + "".join(
    f'<marker id="{i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{c}"/></marker>'
    for i, c in (("m", "#3F3A5A"), ("mr", ROJO), ("mv", VERDE), ("ma", AMBAR))) + '</defs>')
a(f'<rect width="{W}" height="{H}" fill="#fff"/>')
texto(20, 26, ["Proceso de venta de entradas, verificación del pago e ingreso al evento · TicketDrams S.A. (BPMN 2.0)"],
      size=17, weight=700, anchor="start")

# pool y carriles
a(f'<rect x="10" y="{TOP}" width="{W - 20}" height="{H_POOL}" fill="none" stroke="#160F2E" stroke-width="1.7"/>')
a(f'<rect x="10" y="{TOP}" width="38" height="{H_POOL}" fill="#160F2E"/>')
a(f'<text x="29" y="{TOP + H_POOL / 2}" fill="#fff" font-size="14" font-weight="700" text-anchor="middle" dominant-baseline="central" '
  f'transform="rotate(-90 29 {TOP + H_POOL / 2})">TicketDrams S.A.</text>')
ETQ = {S: ["TicketDrams", "ERP (sistema)"], O: ["Organizador", "(puerta del", "evento)"]}
for i, (n, alto) in enumerate(LANES):
    y = Y0[n]
    fondo = "#FAF7FF" if n == S else "#FFFFFF"
    a(f'<rect x="48" y="{y}" width="{W - 58}" height="{alto}" fill="{fondo}" stroke="#D9D3EA" stroke-width="1"/>')
    a(f'<rect x="48" y="{y}" width="{X0 - 58}" height="{alto}" fill="#F1EDF9" stroke="#D9D3EA" stroke-width="1"/>')
    texto((48 + X0) / 2, y + alto / 2, ETQ.get(n, [n]), size=12.5, weight=700, color="#160F2E")

X = dict(s1=185, t1=320, t2=520, g1=700, e1=850, t4=1000, g2=1160, t5=1340, g3=1520,
         t7=1160, g4=1340, e4=1460, db=1590, t6=1740, mis=1770, vx=1940, t8=2040, g5=2200, ex5=2370, e5=2500)
hw, hh, gr, er = TW / 2, TH / 2, 25, 17

# --- elementos
evento(X["s1"], CY[C], "inicio", ["Quiere ir", "a un evento"])
tarea(X["t1"], CY[C], ["Elige evento, localidad", "y cantidad en la tienda"])
tarea(X["t2"], CY[C], ["Inicia sesión o", "crea su cuenta"])
tarea(X["t2"], CY[S], ["Cotiza y valida reglas:", "cupo, máx. 6, cierre 2 h"], sistema=True)
compuerta(X["g1"], CY[S], ["¿Cumple las", "reglas?"])
tarea(X["g1"], CY[C], ["Ve el motivo", "(sin cupo / límite)"], excepcion=True)
evento(X["e1"], CY[C], "fin", ["Compra no", "realizada"])
tarea(X["t4"], CY[C], ["Acepta términos y", "elige forma de pago"])
compuerta(X["g2"], CY[S], ["¿Forma de", "pago?"])
tarea(X["t5"], CY[S], ["Autoriza la tarjeta", "(Luhn, fondos)"], sistema=True)
compuerta(X["g3"], CY[S], ["¿Pago", "aprobado?"])
tarea(X["g3"], CY[C], ["Ve el rechazo; queda", "en el libro (auditoría)"], excepcion=True)
tarea(X["t7"], CY[A], ["Verifica el depósito en", "la cuenta recaudadora"])
compuerta(X["g4"], CY[A], ["¿Depósito correcto", "dentro de 24 h?"], lado="der")
tarea(X["g4"], A2, ["Rechaza: se liberan", "los cupos y se avisa"], excepcion=True)
evento(X["e4"], A2, "fin", ["Reserva", "anulada"])
tarea(X["t6"], CY[S], ["Descuenta cupos, emite", "tickets QR, registra", "VENTA y envía correo"], sistema=True, ancho=200)
tarea(X["mis"], A2, ["Revisa el panel (MIS) y", "la estrategia de precios (DSS)"], ancho=210)
tarea(X["t8"], CY[O], ["Escanea el QR", "en la puerta"])
compuerta(X["g5"], CY[O], ["¿QR válido", "y sin usar?"], lado="abajo")
tarea(X["ex5"], CY[O], ["Niega el ingreso", "(usado / anulado)"], excepcion=True)
evento(X["e5"], CY[O], "fin", ["Ingreso", "negado"])
tarea(X["g5"], CY[S], ["Marca el ticket usado", "y registra CHECKIN"], sistema=True)
evento(X["g5"], CY[C], "fin", ["Asistió al", "evento"], arriba=True)

# --- flujos
flecha([(X["s1"] + er, CY[C]), (X["t1"] - hw, CY[C])])
flecha([(X["t1"] + hw, CY[C]), (X["t2"] - hw, CY[C])])
flecha([(X["t2"], CY[C] + hh), (X["t2"], CY[S] - hh)])
flecha([(X["t2"] + hw, CY[S]), (X["g1"] - gr, CY[S])])
flecha([(X["g1"], CY[S] - gr), (X["g1"], CY[C] + hh)], "No", (X["g1"] + 22, CY[S] - 58), color=ROJO)
flecha([(X["g1"] + hw, CY[C]), (X["e1"] - er, CY[C])], color=ROJO)
flecha([(X["g1"] + gr, CY[S]), (X["t4"], CY[S]), (X["t4"], CY[C] + hh)], "Sí", (X["g1"] + 75, CY[S] - 14), color=VERDE)
flecha([(X["t4"] + hw, CY[C]), (X["g2"], CY[C]), (X["g2"], CY[S] - gr)])
flecha([(X["g2"] + gr, CY[S]), (X["t5"] - hw, CY[S])], "Tarjeta", ((X["g2"] + X["t5"] - hw + gr) / 2, CY[S] - 15))
flecha([(X["g2"], CY[S] + gr), (X["g2"], CY[A] - hh)], "Transferencia", (X["g2"], CY[S] + 62))
flecha([(X["t5"] + hw, CY[S]), (X["g3"] - gr, CY[S])])
flecha([(X["g3"], CY[S] - gr), (X["g3"], CY[C] + hh)], "No", (X["g3"] + 22, CY[S] - 58), color=ROJO)
yr = CY[C] - hh - 14
flecha([(X["g3"], CY[C] - hh), (X["g3"], yr), (X["t4"], yr), (X["t4"], CY[C] - hh)], "reintenta",
       ((X["g3"] + X["t4"]) / 2, yr), color=ROJO, dash=True)
flecha([(X["g3"] + gr, CY[S]), (X["t6"] - 100, CY[S])], "Sí", (X["g3"] + 60, CY[S] - 14), color=VERDE)
flecha([(X["t7"] + hw, CY[A]), (X["g4"] - gr, CY[A])])
flecha([(X["g4"], CY[A] + gr), (X["g4"], A2 - hh)], "No", (X["g4"] + 22, CY[A] + 52), color=ROJO)
flecha([(X["g4"] + hw, A2), (X["e4"] - er, A2)], color=ROJO)
flecha([(X["g4"] + gr, CY[A]), (X["t6"], CY[A]), (X["t6"], CY[S] + hh)], "Sí", (X["g4"] + 70, CY[A] - 14), color=VERDE)
flecha([(X["t6"] + 100, CY[S]), (X["vx"], CY[S]), (X["vx"], CY[O]), (X["t8"] - hw, CY[O])])
texto(X["vx"] - 50, CY[S] - 14, ["día del evento"], size=10.5, color="#6B6488")
flecha([(X["t8"] + hw, CY[O]), (X["g5"] - gr, CY[O])])
flecha([(X["g5"] + gr, CY[O]), (X["ex5"] - hw, CY[O])], "No", (X["g5"] + 50, CY[O] - 14), color=ROJO)
flecha([(X["ex5"] + hw, CY[O]), (X["e5"] - er, CY[O])], color=ROJO)
flecha([(X["g5"], CY[O] - gr), (X["g5"], CY[S] + hh)], "Sí", (X["g5"] - 22, CY[A] + 20), color=VERDE)
flecha([(X["g5"], CY[S] - hh), (X["g5"], CY[C] + er)])
# datos hacia el MIS/DSS
a(f'<path d="M{X["t6"] + 60} {CY[S] + hh} L{X["t6"] + 60} {A2 - hh}" stroke="#7D7896" stroke-width="1.4" stroke-dasharray="3 4" fill="none" marker-end="url(#m)"/>')
texto(X["t6"] + 68, CY[A] + 30, ["ventas, tickets y", "transacciones"], size=10.5, color="#6B6488", anchor="start")

# almacén de datos MongoDB
x, y = X["db"], A2 - 8
a(f'<g transform="translate({x - 36},{y - 32})"><path d="M0 8 Q36 -6 72 8 L72 54 Q36 68 0 54 Z" fill="#E8F6EC" stroke="{VERDE}" stroke-width="1.7"/>'
  f'<path d="M0 8 Q36 22 72 8" fill="none" stroke="{VERDE}" stroke-width="1.7"/></g>')
texto(x, y + 12, ["MongoDB"], size=12, weight=700, color="#14532D")
texto(x, y + 50, ["ventas · tickets · transacciones"], size=10.5, color="#4B4766")
a(f'<path d="M{X["mis"] - 105} {A2} L{x + 40} {A2}" stroke="#7D7896" stroke-width="1.4" stroke-dasharray="3 4" fill="none" marker-end="url(#m)"/>')

# leyenda
ly = TOP + H_POOL + 38
lx = 60
for nombre, f, s in (("Tarea de una persona", "#FFFFFF", "#160F2E"), ("Tarea del sistema", "#F3EEFF", VIOLETA), ("Ruta de excepción", "#FFFFFF", ROJO)):
    a(f'<rect x="{lx}" y="{ly - 11}" width="30" height="22" rx="5" fill="{f}" stroke="{s}" stroke-width="1.7"/>')
    texto(lx + 40, ly, [nombre], size=12, color="#4B4766", anchor="start")
    lx += 215
a(f'<path d="M{lx + 15} {ly - 14} L{lx + 29} {ly} L{lx + 15} {ly + 14} L{lx + 1} {ly} Z" fill="#FFF8E6" stroke="{AMBAR}" stroke-width="1.7"/>')
texto(lx + 40, ly, ["Compuerta exclusiva (decisión)"], size=12, color="#4B4766", anchor="start")
lx += 270
a(f'<circle cx="{lx + 14}" cy="{ly}" r="11" fill="#E8F6EC" stroke="{VERDE}" stroke-width="2"/>')
texto(lx + 34, ly, ["Inicio"], size=12, color="#4B4766", anchor="start")
a(f'<circle cx="{lx + 104}" cy="{ly}" r="11" fill="#FDECEC" stroke="{ROJO}" stroke-width="3.5"/>')
texto(lx + 124, ly, ["Fin"], size=12, color="#4B4766", anchor="start")
a(f'<path d="M{lx + 180} {ly} L{lx + 220} {ly}" stroke="#7D7896" stroke-width="1.4" stroke-dasharray="3 4"/>')
texto(lx + 230, ly, ["Flujo de datos"], size=12, color="#4B4766", anchor="start")
a("</svg>")

destino = Path(__file__).with_name("bpmn_ticketdrams.svg")
destino.write_text("\n".join(out), encoding="utf-8")
print("Generado", destino)
