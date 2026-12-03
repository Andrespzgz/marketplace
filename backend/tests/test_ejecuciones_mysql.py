"""Pruebas del flujo contable en una base explícitamente desechable."""
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from unittest.mock import MagicMock, Mock, patch
from uuid import uuid4

from flask import Flask
from werkzeug.exceptions import HTTPException

from app import create_app, db, ejecuciones, proveedor_ejecuciones
from app.config import parametros_db


@unittest.skipUnless(os.environ.get("MYSQL_DATABASE") == "ejecuciones_limpia", "Requiere MySQL desechable")
class EjecucionesMySQLTest(unittest.TestCase):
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
            self.agente = db.ejecutar(
                """INSERT INTO agentes (propietario_id,nombre,descripcion,precio_centavos,categoria,
                                       endpoint_prueba,modelo,estado)
                   VALUES (%s,'Agente','Prueba',400,'texto','https://example.test','simulado/eco-1','aprobado')""",
                (self.cuenta,),
            )
            db.confirmar()

    @staticmethod
    def _cuenta():
        return db.ejecutar(
            """INSERT INTO cuentas (nombre,email,password_hash,rol,estado)
               VALUES ('Prueba',%s,'ficticio','desarrollador','activo')""",
            (uuid4().hex + "@test.invalid",),
        )

    def admitir(self, clave="primera", mensaje="hola"):
        with self.app.app_context():
            _, huella = ejecuciones.validar_invocacion(self.agente, clave, {"mensaje": mensaje})
            return ejecuciones.admitir(
                self.cuenta, self.agente, clave, huella, lambda modelo: ("simulador", modelo),
            )

    def test_version_y_precio_quedan_fijos(self):
        primera, nueva = self.admitir()
        self.assertTrue(nueva)
        with self.app.app_context():
            db.actualizar("UPDATE agentes SET estado='pendiente', version=2, precio_centavos=900 WHERE id=%s",
                          (self.agente,))
            db.confirmar()
        repetida, nueva = self.admitir()
        self.assertFalse(nueva)
        self.assertEqual((repetida["agente_version"], repetida["precio_centavos"]), (1, 400))
        self.assertEqual(primera["id"], repetida["id"])
        with self.assertRaises(HTTPException) as rechazo:
            self.admitir("otra")
        self.assertEqual(rechazo.exception.code, 404)

    def test_concurrencia_entre_claves_distintas(self):
        def intentar(clave):
            try:
                return self.admitir(clave)[1]
            except HTTPException as error:
                return error.code

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(list(pool.map(intentar, ["uno", "dos"])), [True, 402])

    def test_concurrencia_duplicado_y_conflicto(self):
        with ThreadPoolExecutor(2) as pool:
            resultados = list(pool.map(self.admitir, ["misma", "misma"]))
        self.assertCountEqual([nuevo for _, nuevo in resultados], [True, False])
        self.assertEqual(resultados[0][0]["id"], resultados[1][0]["id"])
        with self.assertRaises(HTTPException) as rechazo:
            self.admitir("misma", "cambió")
        self.assertEqual(rechazo.exception.code, 409)

    def test_resultado_y_cobro_se_confirman_juntos(self):
        fila, _ = self.admitir()
        with self.app.app_context():
            with patch("app.ejecuciones.confirmar", side_effect=RuntimeError("falla simulada")):
                with self.assertRaises(RuntimeError):
                    ejecuciones.cerrar_ejecucion(self.cuenta, fila["id"], resultado="respuesta")
        persistida, _ = self.admitir()
        self.assertEqual((persistida["estado"], persistida["resultado"], persistida["cobro_centavos"]),
                         ("pendiente", None, 0))
        with self.app.app_context():
            ejecuciones.cerrar_ejecucion(self.cuenta, fila["id"], resultado="respuesta")
        persistida, _ = self.admitir()
        self.assertEqual((persistida["estado"], persistida["resultado"], persistida["cobro_centavos"]),
                         ("exitosa", "respuesta", 400))

    def test_recuperacion_y_respuesta_tardia(self):
        fila, _ = self.admitir()
        with self.app.app_context():
            db.actualizar(
                """UPDATE ejecuciones_agentes SET creada_en = UTC_TIMESTAMP(6) - INTERVAL 2 MINUTE,
                   reserva_hasta = UTC_TIMESTAMP(6) - INTERVAL 1 MINUTE WHERE id = %s""",
                (fila["id"],),
            )
            db.confirmar()

        def barrer():
            with self.app.app_context():
                return ejecuciones.recuperar_vencidas()

        def finalizar():
            with self.app.app_context():
                return ejecuciones.cerrar_ejecucion(self.cuenta, fila["id"], resultado="tardía")

        with ThreadPoolExecutor(2) as pool:
            barrido = pool.submit(barrer)
            cierre = pool.submit(finalizar)
            barrido.result()
            self.assertEqual(cierre.result()["motivo_fallo"], "reserva_vencida")
        persistida, nueva = self.admitir()
        self.assertFalse(nueva)
        self.assertEqual((persistida["estado"], persistida["resultado"], persistida["cobro_centavos"]),
                         ("fallida", None, 0))
        self.assertTrue(self.admitir("otra")[1])

    def test_fallo_libera_reserva(self):
        fila, _ = self.admitir()
        with self.app.app_context():
            fallo = ejecuciones.cerrar_ejecucion(self.cuenta, fila["id"], motivo_fallo="tiempo_agotado")
        self.assertEqual((fallo["estado"], fallo["cobro_centavos"]), ("fallida", 0))
        self.assertTrue(self.admitir("otra")[1])

    def _cliente_api(self):
        with patch.dict(os.environ, {"CASO": "marketplace", "SECRET_KEY": "clave-ficticia-para-prueba-api-ejecucion"}):
            app = create_app()
        app.config["TESTING"] = True
        return app.test_client()

    def _emitir_clave_de_prueba(self, cuenta):
        clave = "mp_" + uuid4().hex
        db.ejecutar("INSERT INTO verificaciones_cuenta VALUES (%s,'robot',NULL,UTC_TIMESTAMP(6))", (cuenta,))
        db.ejecutar("INSERT INTO credenciales_api VALUES (%s,%s)",
                    (cuenta, sha256(clave.encode("ascii")).hexdigest()))
        return {"Authorization": f"Bearer {clave}"}

    def test_acceso_web_por_sesion_y_origen(self):
        cliente = self._cliente_api()
        url = f"/api/web/agentes/{self.agente}/ejecuciones"
        origen = {"Origin": "http://localhost:8080", "Idempotency-Key": "compartida"}
        datos = {"mensaje": "hola", "precio_centavos": "400"}
        self.assertEqual(cliente.post(url, headers=origen, json=datos).status_code, 401)
        with self.app.app_context():
            clave = self._emitir_clave_de_prueba(self.cuenta)
            otra = self._cuenta()
            db.actualizar("UPDATE cuentas SET rol='admin' WHERE id=%s", (otra,))
            db.confirmar()
        with cliente.session_transaction() as sesion:
            sesion["id_cuenta"] = otra
        self.assertEqual(cliente.post(url, headers=origen, json=datos).status_code, 403)
        with self.app.app_context():
            db.actualizar("UPDATE cuentas SET rol='empresa' WHERE id=%s", (self.cuenta,))
            db.confirmar()
        with cliente.session_transaction() as sesion:
            sesion["id_cuenta"] = self.cuenta
        self.assertEqual(cliente.post(url, headers={**origen, "Origin": "https://otro.test"},
                                      json=datos).status_code, 403)
        self.assertEqual(cliente.get(url).json["saldo_disponible_centavos"], "500")
        with patch("app.proveedor_ejecuciones.invocar", return_value="Resultado") as proveedor:
            self.assertEqual(cliente.post(url, headers=origen,
                             json={**datos, "precio_centavos": "300"}).status_code, 409)
            proveedor.assert_not_called()
            web = cliente.post(url, headers=origen, json=datos)
            api = cliente.post(f"/api/agentes/{self.agente}/ejecuciones", json={"mensaje": "hola"},
                               headers={**clave, "Idempotency-Key": "compartida"})
            proveedor.assert_called_once()
        self.assertEqual(web.status_code, 200)
        self.assertEqual(web.json, api.json)
        self.assertEqual(cliente.get("/api/web/ejecuciones").json["saldo_disponible_centavos"], 100)
        with self.app.app_context():
            db.actualizar("UPDATE cuentas SET estado='suspendido' WHERE id=%s", (self.cuenta,))
            db.confirmar()
        self.assertEqual(cliente.get("/api/web/ejecuciones").status_code, 401)

    def test_web_aisla_historial_y_actividad_y_cuenta_reintentos_una_vez(self):
        consumidor_a = self._cliente_api()
        consumidor_b = self._cliente_api()
        creador_a = self._cliente_api()
        creador_b = self._cliente_api()
        with self.app.app_context():
            id_b, dueno_a, dueno_b = self._cuenta(), self._cuenta(), self._cuenta()
            db.actualizar("UPDATE cuentas SET rol='empresa' WHERE id=%s", (id_b,))
            db.actualizar("UPDATE agentes SET propietario_id=%s, precio_centavos=120 WHERE id=%s",
                          (dueno_a, self.agente))
            agente_b = db.ejecutar(
                """INSERT INTO agentes (propietario_id,nombre,descripcion,precio_centavos,categoria,
                                        endpoint_prueba,modelo,estado)
                   VALUES (%s,'Agente B','Prueba',0,'texto','https://example.test','simulado/eco-1','aprobado')""",
                (dueno_b,),
            )
            db.confirmar()
        for cliente, cuenta_id in (
            (consumidor_a, self.cuenta), (consumidor_b, id_b), (creador_a, dueno_a), (creador_b, dueno_b),
        ):
            with cliente.session_transaction() as sesion:
                sesion["id_cuenta"] = cuenta_id

        def enviar(cliente, agente, clave, precio):
            return cliente.post(
                f"/api/web/agentes/{agente}/ejecuciones",
                headers={"Origin": "http://localhost:8080", "Idempotency-Key": clave},
                json={"mensaje": "mensaje privado", "precio_centavos": precio},
            )

        self.assertEqual(consumidor_b.get("/api/web/ejecuciones").json["ejecuciones"], [])
        with patch("app.proveedor_ejecuciones.invocar", return_value="resultado privado") as proveedor:
            resultado = enviar(consumidor_a, self.agente, "pagada", "120")
            self.assertEqual(resultado.status_code, 200)
            self.assertEqual(resultado.json, enviar(consumidor_a, self.agente, "pagada", "120").json)
            self.assertEqual(enviar(consumidor_b, self.agente, "no-admitida", "120").status_code, 402)
            proveedor.assert_called_once()
            gratis = enviar(consumidor_b, agente_b, "gratuita", "0")
            self.assertEqual(gratis.status_code, 200)
            self.assertEqual(proveedor.call_count, 2)
        with patch("app.proveedor_ejecuciones.invocar",
                   side_effect=proveedor_ejecuciones.FalloProveedor("tiempo_agotado")) as proveedor:
            fallo = enviar(consumidor_a, self.agente, "fallo", "120")
            self.assertEqual(fallo.status_code, 200)
            self.assertEqual(fallo.json, enviar(consumidor_a, self.agente, "fallo", "120").json)
            proveedor.assert_called_once()
        pagada, gratuita, fallida = [r.json["ejecucion"] for r in (resultado, gratis, fallo)]
        self.assertEqual((pagada["cobro_centavos"], fallida["cobro_centavos"]), (120, 0))

        historial_a = consumidor_a.get(f"/api/web/ejecuciones?limite=1&cuenta_id={id_b}").json
        self.assertEqual(historial_a["saldo_disponible_centavos"], 380)
        self.assertEqual([fila["id"] for fila in historial_a["ejecuciones"]], [fallida["id"]])
        anterior = consumidor_a.get(f"/api/web/ejecuciones?antes_de={historial_a['siguiente_antes_de']}").json
        self.assertEqual([fila["id"] for fila in anterior["ejecuciones"]], [pagada["id"]])
        historial_b = consumidor_b.get("/api/web/ejecuciones").json
        self.assertEqual([fila["id"] for fila in historial_b["ejecuciones"]], [gratuita["id"]])
        self.assertEqual(consumidor_b.get(f"/api/web/ejecuciones/{pagada['id']}").status_code, 404)
        self.assertEqual(consumidor_a.get(f"/api/web/ejecuciones/{gratuita['id']}").status_code, 404)
        detalle = consumidor_a.get(f"/api/web/ejecuciones/{pagada['id']}").json["ejecucion"]
        self.assertEqual(detalle["resultado"], "resultado privado")

        with self.app.app_context():
            for fila, fecha in ((pagada, "2025-03-01 23:59:59.999999"),
                                (fallida, "2025-03-02 00:00:00"), (gratuita, "2025-03-01 01:00:00")):
                db.actualizar("UPDATE ejecuciones_agentes SET creada_en=%s WHERE id=%s", (fecha, fila["id"]))
            db.confirmar()
        consulta = "desde=2025-03-01&hasta=2025-03-01"
        ruta_a = f"/api/web/agentes/{self.agente}/actividad"
        ruta_b = f"/api/web/agentes/{agente_b}/actividad"
        self.assertEqual(creador_a.get(f"{ruta_a}?{consulta}").json,
                         {"dias": [{"fecha": "2025-03-01", "total": 1, "exitosas": 1, "fallidas": 0}]})
        segunda = creador_a.get(f"{ruta_a}?desde=2025-03-01&hasta=2025-03-02").json["dias"]
        self.assertEqual(segunda[1], {"fecha": "2025-03-02", "total": 1, "exitosas": 0, "fallidas": 1})
        self.assertEqual(creador_b.get(f"{ruta_b}?{consulta}").json["dias"], [
            {"fecha": "2025-03-01", "total": 1, "exitosas": 1, "fallidas": 0}
        ])
        self.assertEqual(creador_b.get(f"{ruta_a}?{consulta}").status_code, 404)
        self.assertEqual(creador_a.get(f"{ruta_b}?{consulta}").status_code, 404)
        self.assertEqual(consumidor_b.get(f"{ruta_b}?{consulta}").status_code, 403)
        self.assertEqual(creador_a.get(f"{ruta_a}?desde=2025-03-02&hasta=2025-03-01").status_code, 400)
        with self.app.app_context():
            db.actualizar("UPDATE ejecuciones_agentes SET creada_en='2025-03-03' WHERE id=%s", (pagada["id"],))
            db.confirmar()
        historial = consumidor_a.get("/api/web/ejecuciones?limite=1").json
        self.assertEqual(historial["ejecuciones"][0]["id"], pagada["id"])
        anterior = consumidor_a.get(f"/api/web/ejecuciones?antes_de={historial['siguiente_antes_de']}").json
        self.assertEqual([fila["id"] for fila in anterior["ejecuciones"]], [fallida["id"]])

    def test_api_reintento_historial_privado_y_saldo(self):
        cliente = self._cliente_api()
        with self.app.app_context():
            propia = self._emitir_clave_de_prueba(self.cuenta)
            ajena = self._emitir_clave_de_prueba(self._cuenta())
            db.confirmar()
        url = f"/api/agentes/{self.agente}/ejecuciones"
        self.assertEqual(cliente.post(url, json={"mensaje": "hola"}).status_code, 401)
        with patch("app.proveedor_ejecuciones.invocar", return_value="Respuesta a hola") as invocar:
            primera = cliente.post(url, headers={**propia, "Idempotency-Key": "primera"}, json={"mensaje": "hola"})
            repetida = cliente.post(url, headers={**propia, "Idempotency-Key": "primera"}, json={"mensaje": "hola"})
            sin_saldo = cliente.post(url, headers={**propia, "Idempotency-Key": "otra"}, json={"mensaje": "hola"})
            invocar.assert_called_once()
        self.assertEqual(primera.status_code, 200)
        self.assertEqual(sin_saldo.status_code, 402)
        self.assertEqual(primera.json, repetida.json)
        invocacion = primera.json["ejecucion"]
        historial = cliente.get("/api/ejecuciones", headers=propia).json
        self.assertEqual(historial["saldo_disponible_centavos"], 100)
        self.assertEqual(historial["ejecuciones"][0]["resultado_resumen"], "Respuesta a [entrada omitida]")
        self.assertEqual(cliente.get(f"/api/ejecuciones/{invocacion['id']}", headers=ajena).status_code, 404)
        self.assertEqual(cliente.get("/api/ejecuciones", headers=ajena).json["ejecuciones"], [])

    def test_api_fallo_con_costo_cero_no_reenvia(self):
        cliente = self._cliente_api()
        with self.app.app_context():
            cabeceras = {**self._emitir_clave_de_prueba(self.cuenta), "Idempotency-Key": "tiempo"}
            db.confirmar()
        url = f"/api/agentes/{self.agente}/ejecuciones"
        with patch("app.proveedor_ejecuciones.invocar", side_effect=proveedor_ejecuciones.FalloProveedor("tiempo_agotado")) as invocar:
            primera = cliente.post(url, headers=cabeceras, json={"mensaje": "hola"})
            repetida = cliente.post(url, headers=cabeceras, json={"mensaje": "hola"})
            invocar.assert_called_once()
        self.assertEqual(primera.json, repetida.json)
        self.assertEqual(primera.json["ejecucion"]["estado"], "fallida")
        self.assertEqual(primera.json["ejecucion"]["cobro_centavos"], 0)
        self.assertEqual(cliente.get("/api/ejecuciones", headers=cabeceras).json["saldo_disponible_centavos"], 500)

    def test_openrouter_configurado_con_revision_local(self):
        configuracion = {
            "MARKETPLACE_EJECUCION_PROVEEDOR": "openrouter",
            "MARKETPLACE_OPENROUTER_MODELOS": '{"simulado/eco-1":"proveedor/modelo"}',
            "MARKETPLACE_OPENROUTER_API_KEY": "credencial-ficticia-openrouter",
            "EXTERNAL_API_BASE_URL": "",
            "EXTERNAL_API_KEY": "simulada",
        }
        with patch.dict(os.environ, configuracion):
            cliente = self._cliente_api()
        with self.app.app_context():
            admin = self._cuenta()
            db.actualizar("UPDATE cuentas SET rol='admin' WHERE id = %s", (admin,))
            db.actualizar("UPDATE agentes SET estado='pendiente' WHERE id = %s", (self.agente,))
            cabeceras = {**self._emitir_clave_de_prueba(self.cuenta), "Idempotency-Key": "openrouter"}
            db.confirmar()
        with cliente.session_transaction() as sesion:
            sesion["id_cuenta"] = admin
        origen = {"Origin": "http://localhost:8080"}
        datos_proveedor = {"choices": [{"message": {"role": "assistant", "content": "Respuesta"}}]}
        respuesta_local = Mock(status_code=200)
        respuesta_local.json.return_value = datos_proveedor
        with patch("app.rutas_catalogo.requests.post", return_value=respuesta_local) as post:
            prueba = cliente.post(f"/api/agentes/{self.agente}/probar", headers=origen,
                                  json={"version": 1, "mensaje": "prueba"})
            self.assertEqual(prueba.status_code, 200)
            self.assertEqual(post.call_args.args[0], "http://mock-api:9000/openrouter/api/v1/chat/completions")
            self.assertEqual(post.call_args.kwargs["json"]["model"], "simulado/eco-1")
        decision = cliente.post(f"/api/agentes/{self.agente}/decision", headers=origen,
                                json={"version": 1, "decision": "aprobar"})
        self.assertEqual(decision.status_code, 200)
        respuesta_real = MagicMock(status_code=200)
        respuesta_real.__enter__.return_value = respuesta_real
        respuesta_real.iter_content.return_value = [json.dumps(datos_proveedor).encode()]
        with patch("app.proveedor_ejecuciones.requests.post", return_value=respuesta_real) as post:
            invocacion = cliente.post(f"/api/agentes/{self.agente}/ejecuciones",
                                      headers=cabeceras, json={"mensaje": "hola"})
            self.assertEqual(invocacion.json["ejecucion"]["estado"], "exitosa")
            self.assertEqual(invocacion.json["ejecucion"]["cobro_centavos"], 400)
            post.assert_called_once()
            self.assertEqual(post.call_args.args[0], proveedor_ejecuciones.OPENROUTER_URL)
            self.assertEqual(post.call_args.kwargs["json"]["model"], "proveedor/modelo")
