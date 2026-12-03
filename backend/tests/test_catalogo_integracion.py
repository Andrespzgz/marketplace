"""Prueba de catálogo: requiere base temporal inicializada con tres cuentas ficticias."""
import os
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import mysql.connector
import requests
from app import create_app


@unittest.skipUnless(os.environ.get("CATALOGO_TEST_AISLADO") == "1", "Requiere base temporal aislada")
class CatalogoTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.testing = True
        self.assertEqual(self.app.config["DB"]["host"], "127.0.0.1")
        self.assertEqual(self.app.config["DB"]["port"], 13367)
        self.assertEqual(self.app.config["DB"]["database"], "prueba")
        with mysql.connector.connect(**self.app.config["DB"]) as conexion, conexion.cursor() as cursor:
            cursor.execute("DELETE FROM agentes")
            conexion.commit()
        self.cliente = self.app.test_client()
        self.cliente.environ_base["HTTP_ORIGIN"] = "http://localhost:8080"
        self.datos = {"nombre": "Agente", "descripcion": "Descripción", "precio": "1.20", "categoria": "Texto", "endpoint_prueba": "https://ejemplo.test", "modelo": "simulado/eco-1"}

    def rol(self, id_cuenta):
        with self.cliente.session_transaction() as sesion:
            sesion["id_cuenta"] = id_cuenta

    def test_flujo_revision(self):
        self.rol(3)
        self.assertEqual(self.cliente.post("/api/agentes", json=self.datos).status_code, 403)
        self.rol(1)
        r = self.cliente.post("/api/agentes", json=self.datos)
        self.assertEqual(r.status_code, 201)
        identificador = r.json["id"]
        self.assertEqual(self.cliente.get("/api/catalogo").json["agentes"], [])
        self.rol(2)
        url = f"/api/agentes/{identificador}"
        self.assertEqual(self.cliente.post(url + "/decision", json={"version": 1, "decision": "aprobar"}).status_code, 409)
        self.assertEqual(self.cliente.post(url + "/decision", json={"version": 1, "decision": "rechazar"}).status_code, 200)
        self.rol(1)
        self.assertEqual(self.cliente.put(url, json={**self.datos, "version": 2}).status_code, 200)
        self.rol(2)
        simulador = Mock(status_code=200)
        simulador.json.return_value = {"choices": [{"message": {"content": "respuesta simulada"}}]}
        with patch("app.rutas_catalogo.requests.post", return_value=simulador) as envio:
            self.assertEqual(self.cliente.post(url + "/probar", json={"version": 3, "mensaje": "Hola"}).status_code, 200)
            self.assertEqual(envio.call_args.args[0], "http://mock-api:9000/openrouter/api/v1/chat/completions")
        self.assertEqual(self.cliente.post(url + "/decision", json={"version": 3, "decision": "aprobar"}).status_code, 200)
        publico = self.cliente.get("/api/catalogo").json["agentes"]
        self.assertEqual(len(publico), 1)
        self.assertNotIn("endpoint_prueba", publico[0])
        self.rol(1)
        self.assertEqual(self.cliente.put(url, json={**self.datos, "nombre": "Modificado", "version": 4}).status_code, 200)
        self.assertEqual(self.cliente.get("/api/catalogo").json["agentes"], [])
        self.rol(2)
        self.assertEqual(self.cliente.post(url + "/decision", json={"version": 5, "decision": "aprobar"}).status_code, 409)

    def test_errores_permisos_y_prueba_desactualizada(self):
        self.rol(1)
        respuesta = self.cliente.post("/api/agentes", json=self.datos)
        url = f"/api/agentes/{respuesta.json['id']}"
        self.rol(3)
        self.assertEqual(self.cliente.put(url, json={**self.datos, "version": 1}).status_code, 403)
        with patch("app.rutas_catalogo.requests.post") as envio:
            self.assertEqual(self.cliente.post(url + "/probar", json={"version": 1, "mensaje": "hola"}).status_code, 403)
            envio.assert_not_called()
        self.rol(2)
        with patch("app.rutas_catalogo.requests.post", side_effect=requests.Timeout):
            self.assertEqual(self.cliente.post(url + "/probar", json={"version": 1, "mensaje": "hola"}).status_code, 502)
        invalida = Mock(status_code=200)
        invalida.json.return_value = {"choices": []}
        with patch("app.rutas_catalogo.requests.post", return_value=invalida):
            self.assertEqual(self.cliente.post(url + "/probar", json={"version": 1, "mensaje": "hola"}).status_code, 502)
        self.assertEqual(self.cliente.post(url + "/decision", json={"version": 1, "decision": "aprobar"}).status_code, 409)
        def cambiar_durante_prueba(*args, **kwargs):
            with mysql.connector.connect(**self.app.config["DB"]) as conexion, conexion.cursor() as cursor:
                cursor.execute("UPDATE agentes SET version=version+1 WHERE id=%s", (respuesta.json["id"],))
                conexion.commit()
            resultado = Mock(status_code=200)
            resultado.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
            return resultado
        with patch("app.rutas_catalogo.requests.post", side_effect=cambiar_durante_prueba):
            self.assertEqual(self.cliente.post(url + "/probar", json={"version": 1, "mensaje": "hola"}).status_code, 409)
        self.assertEqual(self.cliente.post(url + "/decision", json={"version": 2, "decision": "aprobar"}).status_code, 409)
        self.app.config["EXTERNAL_API_BASE_URL"] = "https://openrouter.ai/api/v1"
        with patch("app.rutas_catalogo.requests.post") as envio:
            self.assertEqual(self.cliente.post(url + "/probar", json={"version": 2, "mensaje": "hola"}).status_code, 503)
            envio.assert_not_called()
        self.cliente.environ_base["HTTP_ORIGIN"] = "https://no-autorizado.test"
        self.assertEqual(self.cliente.post(url + "/decision", json={"version": 2, "decision": "rechazar"}).status_code, 403)

    def test_simulador_incluido(self):
        ruta = Path(__file__).resolve().parents[2] / "mock-api" / "app.py"
        spec = importlib.util.spec_from_file_location("simulador_catalogo", ruta)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        simulador = modulo.app.test_client()
        modelos = simulador.get("/openrouter/api/v1/models", headers={"Authorization": "Bearer simulada"})
        self.assertEqual({m["id"] for m in modelos.json["data"]}, {"simulado/eco-1", "simulado/resumen-1", "simulado/lento-1"})
        self.rol(1)
        identificador = self.cliente.post("/api/agentes", json=self.datos).json["id"]
        self.rol(2)
        def enviar(url, **kwargs):
            self.assertEqual(url, "http://mock-api:9000/openrouter/api/v1/chat/completions")
            r = simulador.post("/openrouter/api/v1/chat/completions", json=kwargs["json"], headers=kwargs["headers"])
            salida = Mock(status_code=r.status_code)
            salida.json.return_value = r.json
            return salida
        with patch("app.rutas_catalogo.requests.post", side_effect=enviar):
            r = self.cliente.post(f"/api/agentes/{identificador}/probar", json={"version": 1, "mensaje": "Hola"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("simulado/eco-1", r.json["respuesta"])

    def test_propiedad_origen_y_sesion(self):
        self.assertEqual(self.cliente.post("/api/agentes", json=self.datos).status_code, 401)
        self.rol(1)
        self.cliente.environ_base["HTTP_ORIGIN"] = "https://externo.test"
        self.assertEqual(self.cliente.post("/api/agentes", json=self.datos).status_code, 403)
        self.cliente.environ_base["HTTP_ORIGIN"] = "http://localhost:8080"
        self.assertEqual(self.cliente.post("/api/agentes", data="x", content_type="text/plain").status_code, 415)
        with patch("app.rutas_catalogo.requests.post") as envio:
            identificador = self.cliente.post("/api/agentes", json=self.datos).json["id"]
            envio.assert_not_called()
        with mysql.connector.connect(**self.app.config["DB"]) as conexion, conexion.cursor() as cursor:
            cursor.execute("INSERT INTO cuentas(nombre,email,password_hash,rol,estado) VALUES ('Otro','otro-catalogo@test.local','x','desarrollador','activo') ON DUPLICATE KEY UPDATE id=LAST_INSERT_ID(id)")
            otro = cursor.lastrowid
            conexion.commit()
        self.rol(otro)
        self.assertEqual(self.cliente.get("/api/agentes/mios").json["agentes"], [])
        self.assertEqual(self.cliente.put(f"/api/agentes/{identificador}", json={**self.datos, "version": 1}).status_code, 404)
