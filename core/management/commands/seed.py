"""Carga datos de demostración: unos 6 meses de operación de TicketDrams.

Uso:  python manage.py seed      (borra y vuelve a crear los datos)
Todo pasa por los mismos servicios que usa la aplicación (crear evento,
publicar, vender, reembolsar, validar ingreso), así que los datos cumplen las
reglas del negocio y dejan su rastro en el libro de transacciones.
"""
import random
import re
from datetime import datetime, timedelta
from pathlib import Path

from django.core.management.base import BaseCommand

from clientes import services as clientes
from django.contrib.auth.hashers import make_password

from core import correo
from eventos.recintos import buscar as buscar_recinto
from core.auth import crear_usuario
from core.db import get_db
from core.media import guardar_imagen
from organizadores import services as organizadores
from core.utils import ReglaNegocioError, ahora
from eventos import services as eventos
from ventas import services as ventas

NOMBRES_M = ["Carlos Andrés", "Luis Fernando", "Jorge Patricio", "Diego Alejandro", "Mateo Sebastián", "Pablo Esteban",
             "Santiago José", "Juan Carlos", "Kevin Alexander", "Bryan Josué", "Christian David", "Martín Ignacio",
             "Daniel Alejandro", "Andrés Felipe", "Joel Esteban", "Erick Mauricio"]
NOMBRES_F = ["María José", "Ana Lucía", "Gabriela Fernanda", "Valeria Alexandra", "Diana Carolina", "Paola Estefanía",
             "Camila Andrea", "Sofía Belén", "Daniela Sofía", "Doménica Paulina", "Nicole Alejandra", "Emilia Victoria",
             "Karla Michelle", "Andrea Valeria", "Tatiana Belén", "Isabella Martina"]
APELLIDOS = ["Andrade", "Benítez", "Cevallos", "Chiriboga", "Espinoza", "Guerrero", "Herrera", "Jácome", "Llerena",
             "Mena", "Moreno", "Naranjo", "Ortiz", "Paredes", "Quishpe", "Ramírez", "Salazar", "Tapia", "Toapanta",
             "Vásconez", "Villacís", "Yépez", "Zambrano", "Pazmiño", "Cajas", "Proaño", "Rivadeneira", "Albán"]

# (nombre, categoría, organizador, lugar, días desde hoy, hora, localidades [(nombre, precio $, aforo)], ocupación final objetivo)
EVENTOS = [
    ("Noche de Rock Andino · Los Páramos", "Concierto", "Producciones Cóndor", "Casa de la Música", -150, 20,
     [("General", 18, 200), ("Preferencia", 30, 70), ("VIP", 55, 30)], 0.96),
    ("Stand-up: Quiteño de Pura Cepa", "Stand-up", "Risas Ecuador", "Teatro Bolívar", -132, 19,
     [("Platea", 15, 140), ("Palco", 25, 40)], 0.82),
    ("Final Liga Barrial Pichincha 2026", "Deporte", "Liga Barrial Pichincha", "Estadio de Chillogallo", -118, 15,
     [("General", 5, 680), ("Tribuna", 10, 220)], 0.71),
    ("La Casa de Bernarda Alba", "Teatro", "Colectivo Escena Viva", "Teatro Nacional Sucre", -96, 19,
     [("Luneta", 20, 100), ("Balcón", 12, 80)], 0.63),
    ("Festival Sonidos del Pichincha", "Festival", "Mitad del Mundo Live", "Parque Bicentenario", -80, 14,
     [("General", 25, 810), ("Fast Pass", 45, 140), ("VIP", 90, 50)], 0.88),
    ("Jazz en el Bolívar", "Concierto", "Kilómetro Cero Eventos", "Teatro Bolívar", -62, 20,
     [("Platea", 28, 140), ("Palco", 45, 40)], 0.74),
    ("Torneo de Básquet Universitario · Final", "Deporte", "Liga Universitaria Quito", "Coliseo Rumiñahui", -45, 18,
     [("General", 6, 540), ("Preferencia", 12, 140)], 0.58),
    ("Orquesta Juvenil: Clásicos de Cine", "Cultural", "Fundación Música Viva", "Teatro Nacional Sucre", -30, 19,
     [("Luneta", 22, 100), ("Balcón", 14, 80), ("Palco", 35, 30)], 0.91),
    ("Comedia en el Ágora: Risas de Martes", "Stand-up", "Risas Ecuador", "Ágora de la Casa de la Cultura", -16, 20,
     [("General", 12, 270), ("Preferencia", 20, 90)], 0.67),
    ("Muestra de Danza Contemporánea", "Cultural", "Colectivo Escena Viva", "Teatro Variedades", -6, 19,
     [("General", 10, 110)], 0.52),
    # Próximos (en venta)
    ("Electro Mitad del Mundo", "Festival", "Mitad del Mundo Live", "Centro de Convenciones Metropolitano", 0, None,
     [("General", 30, 400), ("VIP", 65, 70)], 0.90),
    ("Sanjuanito Fusión · Gira 2026", "Concierto", "Producciones Cóndor", "Coliseo General Rumiñahui", 9, 20,
     [("General", 20, 220), ("Preferencia", 32, 90), ("Tribuna", 40, 80), ("Butaca", 60, 40)], 0.80),
    ("Hamlet en clave andina", "Teatro", "Colectivo Escena Viva", "Teatro Nacional Sucre", 16, 19,
     [("Luneta", 18, 100), ("Balcón", 10, 80)], 0.35),
    ("Clásico Capitalino Sub-20", "Deporte", "Liga Barrial Pichincha", "Estadio Olímpico Atahualpa", 23, 16,
     [("General", 6, 600), ("Preferencia", 9, 200), ("Tribuna", 12, 160)], 0.45),
    ("Las Voces del Ande · Navidad", "Concierto", "Fundación Música Viva", "Teatro Pumapungo", 20, 19,
     [("Platea", 25, 140), ("Balcón", 15, 60)], 0.86),
    ("Gran Show de Fin de Año · Humor", "Stand-up", "Risas Ecuador", "Teatro Sánchez Aguilar", 30, 21,
     [("Balcón", 15, 200), ("Platea", 25, 120)], 0.40),
    ("Festival Raíces 2027", "Festival", "Kilómetro Cero Eventos", "Plaza de Toros Quito", 52, 13,
     [("General", 28, 600), ("Preferencia", 45, 200), ("Ruedo VIP", 80, 90)], 0.22),
]
DESCRIPCIONES = {
    "Concierto": "Una noche en vivo con lo mejor de la escena local. Puertas abiertas una hora antes.",
    "Stand-up": "Una hora y media de humor quiteño. Recomendado para mayores de 16 años.",
    "Deporte": "Vive la emoción desde la tribuna. Ingreso con ticket QR, sin filas.",
    "Teatro": "Montaje de la compañía con elenco nacional. Duración aproximada: 100 minutos.",
    "Festival": "Escenarios, food trucks y artistas invitados durante toda la jornada.",
    "Cultural": "Una experiencia artística para toda la familia en el corazón de Quito.",
}


AFICHES = Path(__file__).with_name("afiches")
ORGANIZADORES = {
    "Producciones Cóndor": ("condor", "Marco Vinicio Herrera", "condor2026"),
    "Risas Ecuador": ("risas.ecuador", "Daniela Proaño", "risas2026"),
    "Liga Barrial Pichincha": ("liga.pichincha", "Jorge Patricio Mena", "liga2026"),
    "Colectivo Escena Viva": ("escena.viva", "Gabriela Albán", "escena2026"),
    "Mitad del Mundo Live": ("mitad.live", "Santiago Rivadeneira", "mitad2026"),
    "Kilómetro Cero Eventos": ("kmcero", "Valeria Chiriboga", "kmcero2026"),
    "Liga Universitaria Quito": ("liga.u", "Bryan Toapanta", "ligau2026"),
    "Fundación Música Viva": ("musica.viva", "Carmen Yépez", "musica2026"),
}


def slug(t):
    t = t.lower()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ñ", "n")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def cedula(prov=17):
    while True:
        base = f"{prov:02d}{random.randint(0, 5)}{random.randint(0, 999999):06d}"
        total = 0
        for i, d in enumerate(base):
            p = int(d) * (2 if i % 2 == 0 else 1)
            total += p - 9 if p > 9 else p
        ced = base + str((10 - total % 10) % 10)
        if not get_db().clientes.find_one({"cedula": ced}):
            return ced


def tarjeta(valida=True):
    """Tarjetas de prueba que pasan el algoritmo de Luhn."""
    return "4111111111111111" if valida else "4000000000000002"


class Command(BaseCommand):
    help = "Borra y carga datos de demostración de TicketDrams."

    def handle(self, *args, **opts):
        random.seed(2026)
        correo.SILENCIAR = True  # el historial simulado no envía correos reales
        db = get_db()
        for col in ("usuarios", "eventos", "clientes", "ventas", "tickets", "transacciones", "solicitudes",
                    "decisiones", "contadores", "imagenes", "correos"):
            db[col].delete_many({})
        hoy = ahora()
        crear_usuario("admin", "Ángel Yaguache", "admin", "admin123")
        self.orgs = {}
        for empresa, (usuario, nombre, clave) in ORGANIZADORES.items():
            o = organizadores.crear({"username": usuario, "nombre": nombre, "empresa": empresa,
                                     "email": f"{usuario.split('.')[0]}@productora.ec", "telefono": f"09{random.randint(80000000, 99999999)}"},
                                    clave, "admin", fecha=hoy - timedelta(days=random.randint(170, 230)))
            self.orgs[empresa] = o["_id"]

        clientes_ids = self._clientes(hoy)
        compras = []
        self.eventos = []
        for datos in EVENTOS:
            ev, compras_ev = self._evento(datos, hoy)
            self.eventos.append(ev)
            compras += compras_ev
        compras.sort(key=lambda c: c["fecha"])
        hechas = 0
        for c in compras:
            hechas += self._compra(c, clientes_ids)
        self._ajustes_y_accesos(hoy)
        self._cancelado(hoy, clientes_ids)
        self._solicitudes(hoy)
        self._cliente_demo(hoy)
        # El organizador de la liga universitaria ya terminó su evento: cuenta desactivada
        organizadores.cambiar_estado(self.orgs["Liga Universitaria Quito"], False, "admin", "Evento finalizado",
                                     fecha=hoy - timedelta(days=40))
        correo.SILENCIAR = False
        self._correos_demo(hoy)
        self.stdout.write(self.style.SUCCESS(
            f"Datos cargados: {db.eventos.count_documents({})} eventos, {db.clientes.count_documents({})} clientes, "
            f"{db.ventas.count_documents({})} ventas, {db.tickets.count_documents({})} tickets, "
            f"{db.transacciones.count_documents({})} transacciones."))
        self.stdout.write("Administración (/login/): admin/admin123 · organizador de ejemplo: condor/condor2026")
        self.stdout.write("Cliente de la tienda: cliente@ticketdrams.ec / cliente123")

    # ------------------------------------------------------------------
    def _clientes(self, hoy):
        ids = []
        for i in range(240):
            mujer = random.random() < 0.5
            nombres = random.choice(NOMBRES_F if mujer else NOMBRES_M)
            ap = random.sample(APELLIDOS, 2)
            limpio = (nombres.split()[0] + "." + ap[0]).lower()
            for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ñ", "n")):
                limpio = limpio.replace(a, b)
            fecha = hoy - timedelta(days=random.randint(5, 30) if i % 6 == 0 else random.randint(160, 240), hours=random.randint(0, 12))
            c = clientes.crear_cliente({
                "cedula": cedula(random.choice([17, 17, 17, 17, 18, 10, 5])), "nombres": nombres,
                "apellidos": " ".join(ap), "email": f"{limpio}{random.randint(1, 99)}@correo.ec",
                "telefono": f"09{random.randint(80000000, 99999999)}",
                "ciudad": random.choice(["Quito", "Quito", "Quito", "Guayaquil", "Guayaquil", "Cuenca", "Sangolquí", "Ambato"]),
            }, "admin", canal=random.choice(["online", "online", "taquilla"]), fecha=fecha)
            ids.append((c["_id"], fecha))
        return ids

    def _evento(self, datos, hoy):
        nombre, cat, org, lugar, dias, hora, locs, objetivo = datos
        if hora is None:  # evento de hoy, para demostrar el control de acceso
            fecha = (hoy + timedelta(hours=6)).replace(minute=0, second=0)
        else:
            fecha = (hoy + timedelta(days=dias)).replace(hour=hora, minute=0, second=0)
        creado = fecha - timedelta(days=random.randint(50, 65))
        ev = get_db().eventos.insert_one({
            "codigo": None, "nombre": nombre, "categoria": cat, "descripcion": DESCRIPCIONES[cat], "organizador": org,
            "organizador_id": self.orgs.get(org),
            "recinto": lugar, "ciudad": (buscar_recinto(lugar) or {}).get("ciudad", "Quito"), "fecha": fecha, "estado": "borrador", "localidades": [],
            "creado_por": "admin", "fecha_creacion": creado}).inserted_id
        self._afiche(ev, nombre)
        from core.db import siguiente_codigo
        get_db().eventos.update_one({"_id": ev}, {"$set": {"codigo": siguiente_codigo("EVT", 4)}})
        for n, p, aforo in locs:
            eventos.agregar_localidad(ev, n, p * 100, aforo)
        publicado = creado + timedelta(days=random.randint(1, 4))
        eventos.publicar(ev, "admin", fecha=publicado)
        fin = min(hoy, fecha - timedelta(hours=2, minutes=5))
        compras = []
        aforo_total = sum(a for _, _, a in locs)
        # Para los próximos, la ocupación actual es proporcional al tiempo transcurrido
        avance = 1.0 if fecha <= hoy else max(0.0, (fin - publicado).total_seconds() / (fecha - publicado).total_seconds())
        meta = int(aforo_total * objetivo * (0.25 + 0.75 * avance ** 1.6))
        total_seg = (fin - publicado).total_seconds()
        vendidas = 0
        while vendidas < meta and total_seg > 0:
            # Más ventas al lanzamiento y en la última semana
            u = random.random()
            t = u ** 0.6 if random.random() < 0.75 else u * 0.15
            momento = publicado + timedelta(seconds=total_seg * t)
            momento = momento.replace(hour=random.choice([9, 10, 11, 12, 13, 15, 17, 19, 20, 21, 22]), minute=random.randint(0, 59))
            if momento >= fin or momento <= publicado:
                continue
            cant = random.choice([1, 2, 2, 2, 3, 4, 2, 1])
            pesos = [a for _, _, a in locs]
            i = random.choices(range(len(locs)), weights=pesos)[0]
            compras.append({"evento": ev, "loc": eventos._codigo_localidad(locs[i][0]) if i == 0 else None,
                            "idx": i, "cantidad": cant, "fecha": momento})
            vendidas += cant
        return ev, compras

    def _afiche(self, evento_id, nombre):
        archivo = AFICHES / f"{slug(nombre)}.jpg"
        if archivo.exists():
            img = guardar_imagen(archivo.read_bytes(), "image/jpeg", archivo.name, "admin")
            get_db().eventos.update_one({"_id": evento_id}, {"$set": {"imagen_id": img}})

    def _compra(self, c, clientes_ids):
        db = get_db()
        ev = db.eventos.find_one({"_id": c["evento"]})
        loc = ev["localidades"][c["idx"]]
        if loc["disponibles"] < c["cantidad"]:
            disponibles = [l for l in ev["localidades"] if l["disponibles"] >= c["cantidad"]]
            if not disponibles:
                return 0
            loc = disponibles[0]
        candidatos = [cid for cid, f in clientes_ids if f < c["fecha"]]
        if not candidatos:
            return 0
        cliente = random.choice(candidatos)
        online = random.random() < 0.68
        if online:
            metodo = "tarjeta" if random.random() < 0.85 else "transferencia"
        else:
            metodo = random.choice(["efectivo", "efectivo", "tarjeta"])
        rechazo = metodo == "tarjeta" and random.random() < 0.06
        datos = {"numero": tarjeta(not rechazo), "vencimiento": "09/29", "cvv": "123",
                 "referencia": str(random.randint(100000, 99999999)), "recibido_c": 100000}
        try:
            v = ventas.vender(ev["_id"], {loc["codigo"]: c["cantidad"]}, cliente, metodo, datos,
                              "tienda-online" if online else "admin", canal="online" if online else "taquilla",
                              fecha=c["fecha"])
        except ReglaNegocioError:
            return 0
        if v["estado"] == "pendiente":  # el administrador verifica el depósito unas horas después
            verificada = c["fecha"] + timedelta(hours=random.randint(1, 10), minutes=random.randint(0, 59))
            if verificada < min(v["vence"], ahora()):
                if random.random() < 0.94:
                    ventas.confirmar_transferencia(v["_id"], "admin", verificada)
                else:
                    ventas.rechazar_transferencia(v["_id"], "admin", random.choice(
                        ["no se encontró el depósito en la cuenta", "el valor depositado no coincide con el total"]), verificada)
                    return 0
        return 1

    def _correos_demo(self, hoy):
        """Algunos correos reales de ejemplo y transferencias recientes por verificar."""
        db = get_db()
        camila = db.clientes.find_one({"email": "cliente@ticketdrams.ec"})
        correo.bienvenida(camila)
        ultima = db.ventas.find_one({"cliente_id": camila["_id"], "estado": "pagada"}, sort=[("fecha", -1)])
        if ultima:
            correo.tickets_emitidos(ultima)
        abiertos = [e for e in (eventos.resumir(x) for x in db.eventos.find({"estado": "publicado", "fecha": {"$gt": hoy + timedelta(days=3)}}))
                    if e["venta_abierta"]]
        cuenta = 0
        for c in db.clientes.find({"password": {"$exists": False}}).limit(40):
            if cuenta >= 4 or not abiertos:
                break
            ev = random.choice(abiertos)
            loc = next((l for l in ev["localidades"] if l["disponibles"] >= 2), None)
            if not loc:
                continue
            try:
                v = ventas.vender(ev["_id"], {loc["codigo"]: random.choice([1, 2])}, c["_id"], "transferencia",
                                  {"referencia": str(random.randint(10000000, 99999999)),
                                   "banco_origen": random.choice(["Banco Pichincha", "Produbanco", "Banco Guayaquil", "Cooperativa JEP"])},
                                  "tienda-online", "online", fecha=hoy - timedelta(hours=random.randint(1, 15)))
                cuenta += 1
            except ReglaNegocioError:
                continue

    def _ajustes_y_accesos(self, hoy):
        db = get_db()
        for ev in db.eventos.find({"fecha": {"$lt": hoy}}):
            for t in db.tickets.find({"evento_id": ev["_id"], "estado": "valido"}):
                if random.random() < 0.85:
                    try:
                        ventas.registrar_ingreso(t["codigo"], "puerta", ev["fecha"] - timedelta(minutes=random.randint(5, 90)))
                    except ReglaNegocioError:
                        pass
        # Un ajuste de precio histórico en un evento próximo
        ev = db.eventos.find_one({"nombre": "Las Voces del Ande · Navidad"})
        if ev:
            eventos.cambiar_precio(ev["_id"], ev["localidades"][1]["codigo"], 4500, "admin",
                                   "Alta demanda en palcos.", fecha=hoy - timedelta(days=6))
        # Ingresos ya registrados para el evento de hoy (control de acceso en curso)
        hoy_ev = db.eventos.find_one({"nombre": "Electro Mitad del Mundo"})
        if hoy_ev:
            tickets = list(db.tickets.find({"evento_id": hoy_ev["_id"], "estado": "valido"}).limit(40))
            for t in tickets[:25]:
                try:
                    ventas.registrar_ingreso(t["codigo"], "mitad.live", hoy - timedelta(minutes=random.randint(1, 50)))
                except ReglaNegocioError:
                    pass

    def _cancelado(self, hoy, clientes_ids):
        """Un evento cancelado por el organizador, con parte de las compras ya reembolsadas."""
        db = get_db()
        ev = eventos.crear_evento({"nombre": "Concierto Acústico · Bruma", "categoria": "Concierto", "recinto": "Teatro Variedades",
                                   "organizador": "Kilómetro Cero Eventos", "ciudad": "Quito",
                                   "organizador_id": self.orgs["Kilómetro Cero Eventos"],
                                   "fecha": hoy + timedelta(days=12), "descripcion": DESCRIPCIONES["Concierto"]},
                                  "admin", fecha_registro=hoy - timedelta(days=40))
        self._afiche(ev["_id"], ev["nombre"])
        eventos.agregar_localidad(ev["_id"], "General", 2200, 250)
        eventos.publicar(ev["_id"], "admin", fecha=hoy - timedelta(days=38))
        for k in range(14):
            cliente = random.choice(clientes_ids)[0]
            try:
                ventas.vender(ev["_id"], {"GEN": random.choice([1, 2, 2, 3])}, cliente, "tarjeta",
                              {"numero": tarjeta(), "vencimiento": "09/29", "cvv": "123"}, "tienda-online", "online",
                              fecha=hoy - timedelta(days=36 - k * 2))
            except ReglaNegocioError:
                pass
        eventos.cancelar(ev["_id"], "admin", "El artista suspendió su gira por motivos de salud.", fecha=hoy - timedelta(days=4))
        for v in list(db.ventas.find({"evento_id": ev["_id"], "estado": "pagada"}))[:8]:
            ventas.reembolsar(v["_id"], "admin", "Evento cancelado por el organizador.", fecha=hoy - timedelta(days=3))
        # Un borrador listo para publicar
        b = eventos.crear_evento({"nombre": "Noche de Boleros en Guápulo", "categoria": "Concierto",
                                  "recinto": "Casa de la Música", "organizador": "Fundación Música Viva", "ciudad": "Quito",
                                  "organizador_id": self.orgs["Fundación Música Viva"],
                                  "fecha": (hoy + timedelta(days=40)).replace(hour=20, minute=0, second=0),
                                  "descripcion": DESCRIPCIONES["Concierto"]}, "admin", fecha_registro=hoy - timedelta(days=1))
        self._afiche(b["_id"], b["nombre"])
        eventos.agregar_localidad(b["_id"], "General", 2000, 300)

    def _cliente_demo(self, hoy):
        """Cliente con cuenta para probar la tienda: una compra reciente (con derecho a devolución) y otra antigua."""
        db = get_db()
        c = clientes.crear_cliente({"cedula": cedula(17), "nombres": "Camila Andrea", "apellidos": "Rivera Lasso",
                                    "email": "cliente@ticketdrams.ec", "telefono": "0987654321"}, "tienda-online", "online",
                                   fecha=hoy - timedelta(days=60))
        db.clientes.update_one({"_id": c["_id"]}, {"$set": {"password": make_password("cliente123"), "cuenta_desde": hoy - timedelta(days=60)}})
        tarjeta_ok = {"numero": tarjeta(), "vencimiento": "09/29", "cvv": "123"}
        for nombre, loc, n, dias in (("Sanjuanito Fusión · Gira 2026", 1, 2, 3), ("Las Voces del Ande · Navidad", 0, 2, 0.08),
                                     ("Jazz en el Bolívar", 0, 2, 75)):
            ev = db.eventos.find_one({"nombre": nombre})
            if not ev:
                continue
            momento = hoy - timedelta(days=dias)
            if momento >= ev["fecha"] - timedelta(hours=3):
                momento = ev["fecha"] - timedelta(days=4)
            try:
                v = ventas.vender(ev["_id"], {ev["localidades"][loc]["codigo"]: n}, c["_id"], "tarjeta", tarjeta_ok,
                                  "tienda-online", "online", fecha=momento)
                if ev["fecha"] < hoy:
                    for t in db.tickets.find({"venta_id": v["_id"]}):
                        ventas.registrar_ingreso(t["codigo"], "puerta", ev["fecha"] - timedelta(minutes=30))
            except ReglaNegocioError:
                pass

    def _solicitudes(self, hoy):
        db = get_db()
        textos = [
            ("reclamo", "No me llegó el correo con mis entradas", "Compré ayer y no encuentro el correo, ni en spam.", "alta"),
            ("consulta", "¿Puedo ingresar con el QR desde el celular?", "Quisiera saber si debo imprimir el ticket.", "baja"),
            ("cambio_datos", "Corregir mi número de teléfono", "Me registré con un número equivocado.", "baja"),
            ("reclamo", "Me cobraron dos veces", "En el estado de cuenta aparecen dos cargos por la misma compra.", "alta"),
            ("consulta", "¿Hay parqueadero en el lugar del evento?", "Vamos en familia y queremos saber.", "media"),
        ]
        recientes = [v for v in db.ventas.find({"estado": "pagada", "fecha": {"$gte": hoy - timedelta(days=12)}})
                     if v["evento_fecha"] > hoy + timedelta(days=2)]
        random.shuffle(recientes)
        for i, v in enumerate(recientes[:6]):
            dentro = i < 3  # pedidas dentro de las 24 h siguientes a la compra
            pedida = v["fecha"] + (timedelta(hours=random.randint(2, 18)) if dentro else timedelta(days=random.randint(2, 4)))
            if pedida > hoy:
                continue
            sol = clientes.crear_solicitud(v["cliente_id"], "reembolso", "Solicitud de devolución",
                                           f"Ya no podré asistir a {v['evento_nombre']}. ¿Me pueden devolver el dinero?",
                                           "tienda-online", v["codigo"], "alta", fecha=pedida)
            atiende = min(pedida + timedelta(hours=random.randint(1, 4)), hoy)
            try:
                clientes.aprobar_reembolso(sol["_id"], "admin", fecha=atiende)
            except ReglaNegocioError as exc:  # fuera de plazo: se rechaza según los términos
                clientes.responder(sol["_id"], "admin", exc.mensaje, "rechazada", atiende)
        clientes_ids = [c["_id"] for c in db.clientes.find().limit(60)]
        for i, (tipo, asunto, detalle, prioridad) in enumerate(textos * 2):
            s = clientes.crear_solicitud(random.choice(clientes_ids), tipo, asunto, detalle, "admin", "", prioridad,
                                         fecha=hoy - timedelta(days=random.randint(0, 25), hours=random.randint(1, 10)))
            if i % 3 == 0:
                clientes.responder(s["_id"], "admin", "¡Gracias por escribirnos! Ya lo revisamos y quedó solucionado.",
                                   "resuelta", s["fecha"] + timedelta(hours=random.randint(1, 30)))
            elif i % 3 == 1 and i > 4:
                clientes.responder(s["_id"], "admin", "Recibimos tu mensaje, lo estamos revisando.", "en_proceso",
                                   s["fecha"] + timedelta(hours=random.randint(1, 6)))
