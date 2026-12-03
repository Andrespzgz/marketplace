"""Pruebas de programación y despacho en una base explícitamente desechable."""
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from flask import Flask

from app import create_app, db, ejecuciones, programaciones
from app.config import parametros_db


@unittest.skipUnless(os.environ.get("MYSQL_DATABASE") == "programaciones_limpia", "Requiere MySQL desechable")
class ProgramacionesMySQLTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config["DB"] = parametros_db()
        self.app.teardown_appcontext(db.cerrar)
        with self.app.app_context():
            self.cuenta = self._cuenta()
            referido = self._cuenta()
            db.ejecutar("INSERT INTO codigos_referido VALUES (%s,%s)", (self.cuenta, uuid4().hex))
            db.ejecutar("INSERT INTO vinculaciones_referido VALUES (%s,%s)", (referido, self.cuenta))
            db.ejecutar(
                "INSERT INTO verificaciones_cuenta VALUES (%s,'robot',NULL,UTC_TIMESTAMP(6))", (referido,)
            )
            db.ejecutar("INSERT INTO abonos_referido VALUES (%s,500,UTC_TIMESTAMP(6))", (referido,))
            self.agente = self._agente(self.cuenta, 400)
            db.confirmar()

    @staticmethod
    def _cuenta(rol="desarrollador"):
        return db.ejecutar(
            """INSERT INTO cuentas (nombre,email,password_hash,rol,estado)
               VALUES ('Prueba',%s,'ficticio',%s,'activo')""",
            (uuid4().hex + "@test.invalid", rol),
        )

    @staticmethod
    def _agente(propietario_id, precio):
        return db.ejecutar(
            """INSERT INTO agentes (propietario_id,nombre,descripcion,precio_centavos,categoria,
                                   endpoint_prueba,modelo,estado)
               VALUES (%s,'Agente programado','Prueba',%s,'texto','https://example.test',
                       'simulado/eco-1','aprobado')""",
            (propietario_id, precio),
        )

    def _crear_plan(self, tipo="recurrente", *, cuenta_id=None, agente_id=None, umbral=0):
        cuenta_id = cuenta_id or self.cuenta
        agente_id = agente_id or self.agente
        with self.app.app_context():
            if tipo == "recurrente":
                identificador = db.ejecutar(
                    """INSERT INTO programaciones_agentes
                           (cuenta_id,agente_id,tipo,intervalo,mensaje,proxima_ejecucion,creada_en,actualizada_en)
                       VALUES (%s,%s,'recurrente','hora','mensaje programado',
                               TIMESTAMPADD(SECOND,-1,UTC_TIMESTAMP(6)),UTC_TIMESTAMP(6),UTC_TIMESTAMP(6))""",
                    (cuenta_id, agente_id),
                )
            else:
                identificador = db.ejecutar(
                    """INSERT INTO programaciones_agentes
                           (cuenta_id,agente_id,tipo,umbral_centavos,mensaje,creada_en,actualizada_en)
                       VALUES (%s,%s,'condicional',%s,'mensaje programado',UTC_TIMESTAMP(6),UTC_TIMESTAMP(6))""",
                    (cuenta_id, agente_id, umbral),
                )
            db.confirmar()
            return identificador

    def _cliente(self, cuenta_id=None):
        variables = {
            "CASO": "marketplace",
            "SECRET_KEY": "clave-de-prueba-programaciones-32-caracteres",
            "WORKER_TOKEN": "token-interno-de-prueba-programaciones",
            "APP_ALLOWED_ORIGINS": "http://localhost:8080",
            "MARKETPLACE_EJECUCION_PROVEEDOR": "simulador",
            "EXTERNAL_API_BASE_URL": "",
            "LOGIN_LIMIT_DB": f"/tmp/marketplace-login-{uuid4().hex}.sqlite3",
        }
        with patch.dict(os.environ, variables):
            app = create_app()
        app.config["TESTING"] = True
        cliente = app.test_client()
        if cuenta_id is not None:
            with cliente.session_transaction() as sesion:
                sesion["id_cuenta"] = cuenta_id
        return app, cliente

    def test_crear_listar_aislar_pausar_reanudar_y_cancelar(self):
        with self.app.app_context():
            otra_cuenta = self._cuenta()
            db.confirmar()
        app, cliente = self._cliente(self.cuenta)
        origen = {"Origin": "http://localhost:8080"}
        creado = cliente.post(
            "/api/web/programaciones",
            headers=origen,
            json={
                "agente_id": str(self.agente),
                "tipo": "recurrente",
                "intervalo": "hora",
                "mensaje": "  mensaje de prueba  ",
            },
        )
        self.assertEqual(creado.status_code, 201)
        identificador = creado.json["id"]
        intervalo_invalido = cliente.post(
            "/api/web/programaciones",
            headers=origen,
            json={
                "agente_id": str(self.agente),
                "tipo": "recurrente",
                "intervalo": [],
                "mensaje": "mensaje de prueba",
            },
        )
        self.assertEqual(intervalo_invalido.status_code, 400)
        estado_invalido = cliente.post(
            f"/api/web/programaciones/{identificador}/estado", headers=origen, json={"estado": []},
        )
        self.assertEqual(estado_invalido.status_code, 400)
        fila = cliente.get("/api/web/programaciones").json["programaciones"][0]
        self.assertEqual((fila["id"], fila["mensaje"], fila["estado"]), (identificador, "mensaje de prueba", "activa"))

        _, ajeno = self._cliente(otra_cuenta)
        self.assertEqual(ajeno.get("/api/web/programaciones").json["programaciones"], [])
        self.assertEqual(
            ajeno.post(f"/api/web/programaciones/{identificador}/estado", headers=origen,
                       json={"estado": "cancelada"}).status_code,
            404,
        )
        pausa = cliente.post(
            f"/api/web/programaciones/{identificador}/estado", headers=origen, json={"estado": "pausada"},
        )
        self.assertEqual(pausa.status_code, 200)
        reanudada = cliente.post(
            f"/api/web/programaciones/{identificador}/estado", headers=origen, json={"estado": "activa"},
        )
        self.assertEqual(reanudada.status_code, 200)
        cancelada = cliente.post(
            f"/api/web/programaciones/{identificador}/estado", headers=origen, json={"estado": "cancelada"},
        )
        self.assertEqual(cancelada.status_code, 200)
        with app.app_context():
            plan = db.consultar(
                "SELECT estado,proxima_ejecucion FROM programaciones_agentes WHERE id=%s",
                (int(identificador),), uno=True,
            )
            db.confirmar()
        self.assertEqual(plan["estado"], "cancelada")
        self.assertIsNotNone(plan["proxima_ejecucion"])

    def test_recurrencia_reclama_lease_y_cobra_una_sola_vez(self):
        plan_id = self._crear_plan()
        app, _ = self._cliente()
        with app.app_context():
            programaciones._materializar()
            despacho = programaciones._reclamar()
            db.actualizar(
                """UPDATE despachos_programados SET lease_hasta = UTC_TIMESTAMP(6) - INTERVAL 1 SECOND
                   WHERE id = %s""",
                (despacho["id"],),
            )
            db.confirmar()
        with patch("app.proveedor_ejecuciones.invocar", return_value="respuesta programada") as proveedor:
            with app.app_context():
                resultado = programaciones.despachar_siguiente()
            self.assertEqual(resultado["estado"], "exitosa")
            with app.app_context():
                repetido = programaciones.despachar_siguiente()
            self.assertEqual(repetido["resultado"], "sin_pendientes")
            proveedor.assert_called_once()
        with app.app_context():
            filas, saldo = ejecuciones.listar(self.cuenta, None, 10)
            plan = db.consultar(
                """SELECT estado,proxima_ejecucion,
                          proxima_ejecucion > UTC_TIMESTAMP(6) AS proxima_futura
                   FROM programaciones_agentes WHERE id=%s""",
                (plan_id,), uno=True,
            )
            despacho = db.consultar(
                "SELECT estado,ejecucion_id FROM despachos_programados WHERE programacion_id=%s",
                (plan_id,), uno=True,
            )
            db.confirmar()
        self.assertEqual((filas[0]["estado"], saldo), ("exitosa", 100))
        self.assertEqual(plan["estado"], "activa")
        self.assertEqual(plan["proxima_futura"], 1)
        self.assertEqual((despacho["estado"], despacho["ejecucion_id"]), ("terminado", filas[0]["id"]))

    def test_umbral_estricto_y_condicional_de_un_solo_disparo(self):
        plan_id = self._crear_plan("condicional", umbral=500)
        app, _ = self._cliente()
        with patch("app.proveedor_ejecuciones.invocar", return_value="respuesta") as proveedor:
            with app.app_context():
                self.assertEqual(programaciones.despachar_siguiente()["resultado"], "sin_pendientes")
            with app.app_context():
                db.actualizar(
                    "UPDATE programaciones_agentes SET umbral_centavos=499,evaluada_en=NULL WHERE id=%s",
                    (plan_id,),
                )
                db.confirmar()
                resultado = programaciones.despachar_siguiente()
            self.assertEqual(resultado["estado"], "exitosa")
            with app.app_context():
                repetido = programaciones.despachar_siguiente()
            self.assertEqual(repetido["resultado"], "sin_pendientes")
            proveedor.assert_called_once()
        with app.app_context():
            plan = db.consultar("SELECT estado FROM programaciones_agentes WHERE id=%s", (plan_id,), uno=True)
            despachos = db.consultar(
                "SELECT COUNT(*) AS total FROM despachos_programados WHERE programacion_id=%s",
                (plan_id,), uno=True,
            )
            db.confirmar()
        self.assertEqual(plan["estado"], "completada")
        self.assertEqual(despachos["total"], 1)

    def test_condicional_espera_hasta_cubrir_el_precio(self):
        plan_id = self._crear_plan("condicional", umbral=100)
        app, _ = self._cliente()
        with app.app_context():
            db.actualizar("UPDATE agentes SET precio_centavos=600 WHERE id=%s", (self.agente,))
            db.confirmar()
        with patch("app.proveedor_ejecuciones.invocar", return_value="respuesta") as proveedor:
            with app.app_context():
                self.assertEqual(programaciones.despachar_siguiente()["resultado"], "sin_pendientes")
            proveedor.assert_not_called()
            with app.app_context():
                plan = db.consultar(
                    "SELECT estado FROM programaciones_agentes WHERE id=%s", (plan_id,), uno=True,
                )
                db.actualizar("UPDATE agentes SET precio_centavos=400 WHERE id=%s", (self.agente,))
                db.actualizar(
                    "UPDATE programaciones_agentes SET evaluada_en=NULL WHERE id=%s", (plan_id,),
                )
                db.confirmar()
            self.assertEqual(plan["estado"], "activa")
            with app.app_context():
                resultado = programaciones.despachar_siguiente()
            self.assertEqual(resultado["estado"], "exitosa")
            proveedor.assert_called_once()

    def test_saldo_insuficiente_pausa_sin_invocar(self):
        with self.app.app_context():
            cuenta_sin_saldo = self._cuenta()
            db.confirmar()
        plan_id = self._crear_plan(cuenta_id=cuenta_sin_saldo)
        app, _ = self._cliente()
        with patch("app.proveedor_ejecuciones.invocar") as proveedor:
            with app.app_context():
                resultado = programaciones.despachar_siguiente()
            proveedor.assert_not_called()
        with app.app_context():
            plan = db.consultar(
                "SELECT estado,motivo_estado FROM programaciones_agentes WHERE id=%s",
                (plan_id,), uno=True,
            )
            despachoes = db.consultar(
                "SELECT COUNT(*) AS total FROM despachos_programados WHERE programacion_id=%s",
                (plan_id,), uno=True,
            )
            db.confirmar()
        self.assertEqual(resultado["resultado"], "sin_pendientes")
        self.assertEqual((plan["estado"], plan["motivo_estado"]), ("pausada", "saldo_insuficiente"))
        self.assertEqual(despachoes["total"], 0)

    def test_cuenta_inactiva_o_agente_no_aprobado_pausan_el_plan(self):
        plan_agente = self._crear_plan()
        with self.app.app_context():
            cuenta_inactiva = self._cuenta()
            db.confirmar()
        plan_cuenta = self._crear_plan(cuenta_id=cuenta_inactiva)
        with self.app.app_context():
            db.actualizar("UPDATE agentes SET estado='pendiente' WHERE id=%s", (self.agente,))
            db.actualizar("UPDATE cuentas SET estado='suspendido' WHERE id=%s", (cuenta_inactiva,))
            db.confirmar()
        app, _ = self._cliente()
        with patch("app.proveedor_ejecuciones.invocar") as proveedor:
            with app.app_context():
                programaciones.despachar_siguiente()
                programaciones.despachar_siguiente()
            proveedor.assert_not_called()
        with app.app_context():
            planes = db.consultar(
                """SELECT id,estado,motivo_estado FROM programaciones_agentes
                   WHERE id IN (%s,%s) ORDER BY id""",
                (plan_agente, plan_cuenta),
            )
            db.confirmar()
        self.assertEqual(
            [(fila["estado"], fila["motivo_estado"]) for fila in planes],
            [("pausada", "agente_no_disponible"), ("pausada", "cuenta_inactiva")],
        )

    def test_endpoint_interno_exige_token(self):
        app, cliente = self._cliente()
        self.assertEqual(cliente.post("/api/internal/programaciones/despachar").status_code, 401)
        with patch("app.proveedor_ejecuciones.invocar", return_value="respuesta") as proveedor:
            response = cliente.post(
                "/api/internal/programaciones/despachar",
                headers={"X-Internal-Token": app.config["WORKER_TOKEN"]},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["resultado"], "sin_pendientes")
        proveedor.assert_not_called()

    def test_programacion_completa_usa_el_simulador_y_cobra(self):
        self._crear_plan("condicional", umbral=0)
        app, _ = self._cliente()
        with app.app_context():
            resultado = programaciones.despachar_siguiente()
            historial, saldo = ejecuciones.listar(self.cuenta, None, 10)
        self.assertEqual(resultado["estado"], "exitosa")
        self.assertEqual((historial[0]["estado"], historial[0]["cobro_centavos"], saldo), ("exitosa", 400, 100))
