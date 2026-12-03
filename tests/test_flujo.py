"""Pruebas del flujo integrado (TPS → inventario → MIS/DSS) y de las excepciones.

Ejecutar:  python manage.py test tests -v 2
Usan una base MongoDB en memoria (mongomock), así no tocan los datos reales.
"""
from datetime import timedelta

from django.test import SimpleTestCase, override_settings

from clientes import services as clientes
from core import db as core_db
from core.utils import ReglaNegocioError, ahora, cedula_valida, tarjeta_valida
from eventos import services as eventos
from gerencia import dss, mis
from ventas import services as ventas

OK = {"numero": "4111111111111111", "vencimiento": "12/29", "cvv": "123"}
RECHAZADA = {"numero": "4000000000000002", "vencimiento": "12/29", "cvv": "123"}


@override_settings(MONGO_URI="mongomock://", MONGO_DB_NAME="ticketdrams_test")
class Base(SimpleTestCase):
    def setUp(self):
        core_db.reset_db_for_tests()
        self.db = core_db.get_db()
        self.ev = eventos.crear_evento({"nombre": "Concierto de prueba", "categoria": "Concierto", "recinto": "Teatro",
                                        "fecha": ahora() + timedelta(days=10)}, "admin")
        eventos.agregar_localidad(self.ev["_id"], "General", 2000, 10)
        eventos.agregar_localidad(self.ev["_id"], "VIP", 5000, 2)
        eventos.publicar(self.ev["_id"], "admin")
        self.cli = clientes.crear_cliente({"cedula": "1712345675", "nombres": "ana", "apellidos": "paz",
                                           "email": "ana@correo.ec"}, "taquilla")

    def tearDown(self):
        core_db.reset_db_for_tests()

    def loc(self, codigo):
        return next(l for l in self.db.eventos.find_one({"_id": self.ev["_id"]})["localidades"] if l["codigo"] == codigo)


class Validaciones(SimpleTestCase):
    def test_cedula_y_tarjeta(self):
        self.assertTrue(cedula_valida("1712345675"))
        self.assertFalse(cedula_valida("1712345678"))
        self.assertTrue(tarjeta_valida("4111 1111 1111 1111"))
        self.assertFalse(tarjeta_valida("4111 1111 1111 1112"))


class Ventas(Base):
    def test_caso_valido_venta_descuenta_inventario(self):
        """Caso válido: la venta (Ventas) descuenta cupos del evento (Eventos) y emite tickets."""
        v = ventas.vender(self.ev["_id"], {"GEN": 3, "VIP": 1}, self.cli["_id"], "tarjeta", OK, "tienda", "online")
        self.assertEqual(v["estado"], "pagada")
        self.assertEqual(v["subtotal_c"], 3 * 2000 + 5000)
        self.assertEqual(v["cargo_c"], round(11000 * 0.08))
        self.assertEqual(self.loc("GEN")["disponibles"], 7)
        self.assertEqual(self.loc("VIP")["vendidas"], 1)
        self.assertEqual(self.db.tickets.count_documents({"venta_id": v["_id"], "estado": "valido"}), 4)
        tx = self.db.transacciones.find_one({"venta_id": v["_id"], "tipo": "VENTA"})
        self.assertEqual(tx["evento_id"], self.ev["_id"])       # trazabilidad

    def test_excepcion_pago_rechazado_libera_cupos(self):
        """Excepción: si el banco rechaza el pago, no hay tickets y el inventario queda igual."""
        with self.assertRaises(ReglaNegocioError):
            ventas.vender(self.ev["_id"], {"VIP": 2}, self.cli["_id"], "tarjeta", RECHAZADA, "tienda", "online")
        self.assertEqual(self.loc("VIP")["disponibles"], 2)
        self.assertEqual(self.db.ventas.find_one()["estado"], "rechazada")
        self.assertEqual(self.db.tickets.count_documents({}), 0)
        self.assertIsNotNone(self.db.transacciones.find_one({"estado": "rechazada"}))

    def test_excepcion_no_se_sobrevende(self):
        ventas.vender(self.ev["_id"], {"VIP": 2}, self.cli["_id"], "efectivo", {"recibido_c": 20000}, "taquilla")
        with self.assertRaises(ReglaNegocioError):
            ventas.vender(self.ev["_id"], {"VIP": 1}, self.cli["_id"], "efectivo", {"recibido_c": 20000}, "taquilla")
        self.assertEqual(self.loc("VIP")["disponibles"], 0)

    def test_limites_por_compra_y_por_cliente(self):
        with self.assertRaises(ReglaNegocioError):
            ventas.cotizar(self.db.eventos.find_one(), {"GEN": 7})
        ventas.vender(self.ev["_id"], {"GEN": 6}, self.cli["_id"], "efectivo", {"recibido_c": 20000}, "taquilla")
        with self.assertRaises(ReglaNegocioError):  # 6 + 1 > 6 por persona y evento
            ventas.vender(self.ev["_id"], {"GEN": 1}, self.cli["_id"], "efectivo", {"recibido_c": 20000}, "taquilla")

    def test_efectivo_solo_en_taquilla(self):
        with self.assertRaises(ReglaNegocioError):
            ventas.vender(self.ev["_id"], {"GEN": 1}, self.cli["_id"], "efectivo", {"recibido_c": 5000}, "tienda", "online")


class Reembolsos(Base):
    def test_reembolso_desde_atencion_devuelve_cupos(self):
        """Integración: la solicitud aprobada en Clientes ejecuta el reembolso en Ventas y repone el inventario."""
        v = ventas.vender(self.ev["_id"], {"GEN": 2}, self.cli["_id"], "tarjeta", OK, "tienda", "online")
        sol = clientes.crear_solicitud(self.cli["_id"], "reembolso", "No podré ir", "", "admin", v["codigo"])
        clientes.aprobar_reembolso(sol["_id"], "admin")
        self.assertEqual(self.db.ventas.find_one({"_id": v["_id"]})["estado"], "reembolsada")
        self.assertEqual(self.loc("GEN")["disponibles"], 10)
        self.assertEqual(self.db.tickets.count_documents({"venta_id": v["_id"], "estado": "anulado"}), 2)
        self.assertEqual(self.db.solicitudes.find_one({"_id": sol["_id"]})["estado"], "resuelta")

    def test_excepcion_no_hay_reembolso_despues_de_24_horas(self):
        """Términos y condiciones: la devolución solo procede dentro de las 24 h siguientes a la compra."""
        v = ventas.vender(self.ev["_id"], {"GEN": 1}, self.cli["_id"], "tarjeta", OK, "tienda", "online")
        with self.assertRaises(ReglaNegocioError):
            ventas.reembolsar(v["_id"], "admin", "", fecha=ahora() + timedelta(hours=25))
        self.assertEqual(self.loc("GEN")["disponibles"], 9)
        # Si el evento se cancela, la devolución sí procede aunque hayan pasado las 24 h
        eventos.cancelar(self.ev["_id"], "admin", "Lluvia")
        ventas.reembolsar(v["_id"], "admin", "", fecha=ahora() + timedelta(hours=25))
        self.assertEqual(self.loc("GEN")["disponibles"], 10)


class Acceso(Base):
    def test_ticket_solo_entra_una_vez(self):
        v = ventas.vender(self.ev["_id"], {"GEN": 1}, self.cli["_id"], "tarjeta", OK, "tienda", "online")
        codigo = v["tickets"][0]
        hora = self.db.eventos.find_one()["fecha"] - timedelta(hours=1)
        ventas.registrar_ingreso(codigo, "taquilla", hora)
        with self.assertRaises(ReglaNegocioError):
            ventas.registrar_ingreso(codigo, "taquilla", hora)
        with self.assertRaises(ReglaNegocioError):  # fuera del horario de apertura
            otro = ventas.vender(self.ev["_id"], {"GEN": 1}, self.cli["_id"], "tarjeta", OK, "tienda", "online")
            ventas.registrar_ingreso(otro["tickets"][0], "taquilla", ahora())


class Gerencia(Base):
    def test_mis_ocupacion_y_ventas(self):
        ventas.vender(self.ev["_id"], {"GEN": 6}, self.cli["_id"], "tarjeta", OK, "tienda", "online")
        fecha_ev = self.db.eventos.find_one()["fecha"]
        oc = mis.ocupacion(fecha_ev)
        self.assertAlmostEqual(oc["valor"], 6 / 12 * 100)
        self.assertEqual(mis.ventas_netas(ahora())["valor_c"], 12000 + 960)

    def test_dss_recomienda_y_cambia_con_supuestos(self):
        a = dss.analizar(self.ev["_id"], "GEN", elasticidad=1.4, ajuste=0, ocup_min=0)
        self.assertEqual(len(a["alternativas"]), 6)
        factibles = [x for x in a["alternativas"] if x["factible"]]
        if a["recomendada"]:
            self.assertEqual(a["recomendada"]["ingreso_c"], max(x["ingreso_c"] for x in factibles))
        # El precio aplicado no puede bajar del mínimo del organizador
        with self.assertRaises(ReglaNegocioError):
            eventos.cambiar_precio(self.ev["_id"], "GEN", 500, "admin")


class Cuentas(Base):
    def test_cliente_se_registra_e_ingresa(self):
        from clientes import cuentas
        c = cuentas.registrar({"cedula": "1710034065", "nombres": "luis", "apellidos": "mena", "email": "luis@correo.ec"},
                              "clave-segura", "clave-segura")
        self.assertEqual(cuentas.autenticar("luis@correo.ec", "clave-segura")["_id"], c["_id"])
        with self.assertRaises(ReglaNegocioError):
            cuentas.autenticar("luis@correo.ec", "otra")
        with self.assertRaises(ReglaNegocioError):  # la misma cédula no puede tener dos cuentas
            cuentas.registrar({"cedula": "1710034065", "nombres": "x", "apellidos": "y", "email": "x@y.ec"}, "12345678", "12345678")

    def test_cliente_de_taquilla_activa_su_cuenta(self):
        from clientes import cuentas
        c = cuentas.registrar({"cedula": "1712345675", "nombres": "ana", "apellidos": "paz", "email": "ana@correo.ec"},
                              "clave-segura", "clave-segura")
        self.assertEqual(c["_id"], self.cli["_id"])  # reutiliza el cliente creado en taquilla

    def test_organizador_solo_lo_crea_el_admin_y_se_desactiva(self):
        from organizadores import services as org
        o = org.crear({"username": "condor", "nombre": "Marco", "empresa": "Producciones Cóndor"}, "condor2026", "admin")
        self.db.eventos.update_one({"_id": self.ev["_id"]}, {"$set": {"organizador_id": o["_id"]}})
        with self.assertRaises(ReglaNegocioError):  # tiene un evento en venta
            org.cambiar_estado(o["_id"], False, "admin")
        self.db.eventos.update_one({"_id": self.ev["_id"]}, {"$set": {"fecha": ahora() - timedelta(days=1)}})
        org.cambiar_estado(o["_id"], False, "admin", "Evento finalizado")
        self.assertFalse(self.db.usuarios.find_one({"_id": o["_id"]})["activo"])
        self.assertEqual(org.resumen(self.db.usuarios.find_one({"_id": o["_id"]}))["eventos"][0]["_id"], self.ev["_id"])


class Transferencias(Base):
    def _transferir(self, ref="00123456", cliente=None, items=None, fecha=None):
        return ventas.vender(self.ev["_id"], items or {"GEN": 2}, (cliente or self.cli)["_id"], "transferencia",
                             {"referencia": ref, "banco_origen": "Produbanco"}, "tienda", "online", fecha=fecha)

    def test_transferencia_queda_pendiente_y_al_confirmar_emite_tickets(self):
        """La transferencia online reserva cupos sin emitir tickets; el admin confirma y recién ahí se emiten."""
        from django.core import mail

        cli = clientes.crear_cliente({"cedula": "1710034065", "nombres": "luis", "apellidos": "mora",
                                      "email": "luis.mora@gmail.com"}, "tienda")
        v = self._transferir(cliente=cli)
        self.assertEqual(v["estado"], "pendiente")
        self.assertEqual(self.loc("GEN")["disponibles"], 8)                    # cupos retenidos
        self.assertEqual(self.db.tickets.count_documents({}), 0)                # sin tickets todavía
        self.assertEqual(mail.outbox[-1].subject.split(":")[0], f"Recibimos tu reserva {v['codigo']}")
        ventas.confirmar_transferencia(v["_id"], "admin")
        self.assertEqual(self.db.ventas.find_one({"_id": v["_id"]})["estado"], "pagada")
        self.assertEqual(self.db.tickets.count_documents({"venta_id": v["_id"]}), 2)
        self.assertIn("Tus entradas", mail.outbox[-1].subject)                  # correo con los QR
        self.assertEqual(len(mail.outbox[-1].attachments), 2)
        with self.assertRaises(ReglaNegocioError):                               # no se confirma dos veces
            ventas.confirmar_transferencia(v["_id"], "admin")

    def test_excepcion_transferencia_rechazada_o_vencida_libera_cupos(self):
        v = self._transferir()
        ventas.rechazar_transferencia(v["_id"], "admin", "no llegó el depósito")
        self.assertEqual(self.loc("GEN")["disponibles"], 10)
        v2 = self._transferir(ref="99887766", fecha=ahora() - timedelta(hours=30))
        self.assertEqual(ventas.expirar_transferencias(), 1)
        self.assertEqual(self.db.ventas.find_one({"_id": v2["_id"]})["estado"], "rechazada")
        self.assertEqual(self.loc("GEN")["disponibles"], 10)

    def test_excepcion_comprobante_repetido(self):
        self._transferir(ref="55555555")
        with self.assertRaises(ReglaNegocioError):
            self._transferir(ref="55555555")

    def test_reserva_pendiente_cuenta_para_el_limite_por_cliente(self):
        self._transferir(items={"GEN": 6})
        with self.assertRaises(ReglaNegocioError):
            ventas.vender(self.ev["_id"], {"GEN": 3}, self.cli["_id"], "tarjeta", OK, "tienda", "online")


class Recuperacion(Base):
    def test_olvide_mi_contrasena(self):
        from clientes import cuentas

        c = cuentas.registrar({"cedula": "1710034065", "nombres": "Luis", "apellidos": "Mora", "email": "luis@gmail.com",
                               "telefono": "0991234567"}, "clave-vieja", "clave-vieja")
        self.assertIsNone(cuentas.solicitar_recuperacion("nadie@gmail.com", "http://x"))  # no revela nada
        token = cuentas.solicitar_recuperacion("luis@gmail.com", "http://x")
        self.assertNotEqual(self.db.clientes.find_one({"_id": c["_id"]})["recuperacion"]["hash"], token)  # solo el hash
        cuentas.restablecer(token, "clave-nueva-1", "clave-nueva-1")
        self.assertEqual(cuentas.autenticar("luis@gmail.com", "clave-nueva-1")["_id"], c["_id"])
        with self.assertRaises(ReglaNegocioError):                                # el enlace sirve una sola vez
            cuentas.restablecer(token, "otra-clave-2", "otra-clave-2")


class Asientos(Base):
    def test_asientos_elegidos_quedan_en_los_tickets(self):
        v = ventas.vender(self.ev["_id"], {"GEN": 2}, self.cli["_id"], "tarjeta", OK, "tienda", "online",
                          asientos_elegidos={"GEN": [3, 4]})
        tks = list(self.db.tickets.find({"venta_id": v["_id"]}))
        self.assertEqual(sorted(t["asiento"] for t in tks), [3, 4])
        self.assertTrue(all(t["asiento_txt"].startswith("Fila A") for t in tks))
        self.assertEqual(sorted(self.loc("GEN")["ocupados"]), [3, 4])

    def test_excepcion_asiento_ya_vendido(self):
        ventas.vender(self.ev["_id"], {"GEN": 1}, self.cli["_id"], "tarjeta", OK, "tienda", "online", asientos_elegidos={"GEN": [5]})
        otro = clientes.crear_cliente({"cedula": "1710034065", "nombres": "luis", "apellidos": "mora", "email": "l@correo.ec"}, "t")
        with self.assertRaises(ReglaNegocioError):
            ventas.vender(self.ev["_id"], {"GEN": 1}, otro["_id"], "tarjeta", OK, "tienda", "online", asientos_elegidos={"GEN": [5]})
        self.assertEqual(self.loc("GEN")["disponibles"], 9)          # el intento fallido no descuenta cupos

    def test_bloqueo_temporal_y_liberacion_al_rechazar(self):
        from eventos import asientos
        ev = self.db.eventos.find_one({"_id": self.ev["_id"]})
        asientos.bloquear(ev, {"GEN": [7, 8]}, "carrito-1")
        with self.assertRaises(ReglaNegocioError):                     # otro carrito no puede apartar el mismo asiento
            asientos.bloquear(ev, {"GEN": [8]}, "carrito-2")
        self.assertNotIn(7, asientos.asignar(ev, "GEN", 6))            # la asignación automática respeta lo apartado
        with self.assertRaises(ReglaNegocioError):
            ventas.vender(self.ev["_id"], {"GEN": 1}, self.cli["_id"], "tarjeta", {**OK, "numero": "4000000000000002"},
                          "tienda", "online", asientos_elegidos={"GEN": [7]})
        self.assertNotIn(7, self.loc("GEN").get("ocupados", []))      # pago rechazado: el asiento vuelve a estar libre

    def test_datos_de_factura(self):
        self.assertTrue(ventas.ruc_valido("1710034065001"))
        self.assertFalse(ventas.ruc_valido("1710034065000"))
        self.assertIn("f_identificacion", ventas.validar_factura({"tipo": "otro", "tipo_id": "RUC", "identificacion": "123",
                                                                  "razon_social": "Empresa", "direccion": "Quito centro", "email": "a@b.ec"}))
        v = ventas.vender(self.ev["_id"], {"GEN": 1}, self.cli["_id"], "tarjeta", OK, "tienda", "online",
                          factura={"tipo": "consumidor_final"})
        self.assertEqual(v["factura"]["identificacion"], "9999999999999")
