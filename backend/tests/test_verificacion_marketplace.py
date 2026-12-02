"""Pruebas sobre MySQL y Mailpit de uso exclusivo para el ensayo."""

import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event
from time import sleep
from unittest.mock import patch
from urllib.request import urlopen
from uuid import uuid4

import mysql.connector
from cryptography.fernet import Fernet

from app import correos_verificacion, create_app, rutas_auth, seed, verificacion
from app.config import parametros_db
from app.contrasenas import generar_hash


@unittest.skipUnless(os.environ.get("MARKETPLACE_TEST_MYSQL") == "1", "Requiere MySQL aislado")
class VerificacionMarketplaceTest(unittest.TestCase):
    password = "password-ficticio-verificacion"
    token = "token-ficticio-aislado-verificacion-robot"
    origen = "http://127.0.0.1:8080"

    @classmethod
    def setUpClass(cls):
        cls.hash_password = generar_hash(cls.password)

    def setUp(self):
        self.assertEqual(os.environ.get("MYSQL_DATABASE"), "marketplace_auth_test")
        self.assertTrue(os.environ.get("DB_HOST"))
        temporal = TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        base = f"marketplace_verificacion_test_{uuid4().hex}"
        config = parametros_db()
        config.pop("database")
        with mysql.connector.connect(**config) as conn, conn.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE {base}")
        entorno = patch.dict(os.environ, {
            "CASO": "marketplace",
            "MYSQL_DATABASE": base,
            "SECRET_KEY": "firma-ficticia-para-pruebas-de-verificacion",
            "APP_ALLOWED_ORIGINS": self.origen,
            "WORKER_TOKEN": self.token,
            "MARKETPLACE_VERIFICATION_KEY": Fernet.generate_key().decode(),
            "LOGIN_LIMIT_DB": str(Path(temporal.name) / "login.sqlite3"),
        })
        entorno.start()
        self.addCleanup(entorno.stop)
        scripts = Path(__file__).resolve().parents[2] / "database/init"
        self.aplicar_sql(scripts / "01-esquema-base.sql")
        self.admin_id = self.cuenta("Admin", "admin-auditoria@marketplace.test", "admin", "activo")
        self.ref_id = self.cuenta("Referidor", "referidor@marketplace.test", "empresa", "activo")
        anteriores = self.sql("SELECT * FROM cuentas ORDER BY id")
        for _ in range(2):
            self.aplicar_sql(scripts / "02-modulos.sql")
        self.assertEqual(self.sql("SELECT * FROM cuentas ORDER BY id"), anteriores)
        self.app = create_app()
        self.app.testing = True

    def aplicar_sql(self, archivo):
        for sentencia in archivo.read_text(encoding="utf-8").split(";"):
            if sentencia.strip():
                self.sql(sentencia)

    def sql(self, sentencia, parametros=()):
        with mysql.connector.connect(**parametros_db()) as conn, conn.cursor(dictionary=True) as cursor:
            cursor.execute(sentencia, parametros)
            if cursor.with_rows:
                return cursor.fetchall()
            conn.commit()
            return cursor.lastrowid

    def cuenta(self, nombre, email, rol="empresa", estado="pendiente"):
        return self.sql(
            "INSERT INTO cuentas (nombre,email,password_hash,rol,estado) VALUES (%s,%s,%s,%s,%s)",
            (nombre, email, self.hash_password, rol, estado),
        )

    def cliente(self, email=None, password=None):
        cliente = self.app.test_client()
        cliente.environ_base["HTTP_ORIGIN"] = self.origen
        if email:
            respuesta = cliente.post(
                "/api/auth/ingresar", json={"email": email, "password": password or self.password}
            )
            self.assertEqual(respuesta.status_code, 200)
        return cliente

    def admin(self):
        return self.cliente("admin-auditoria@marketplace.test")

    def interno(self, ruta, metodo="POST"):
        return self.app.test_client().open(
            "/api/internal/aprobaciones" + ruta,
            method=metodo, headers={"X-Internal-Token": self.token},
        )

    def estado(self, cuenta_id):
        return self.sql("SELECT estado FROM cuentas WHERE id = %s", (cuenta_id,))[0]["estado"]

    def test_autorizacion_y_elegibilidad_se_comprueban_en_backend(self):
        no_elegible = self.cuenta("Li", "manual@marketplace.test")
        elegible = self.cuenta("Perfil completo", "auto@marketplace.test")
        anonimo = self.cliente()
        ref = self.cliente("referidor@marketplace.test")
        self.assertEqual(anonimo.get("/api/aprobaciones").status_code, 401)
        self.assertEqual(ref.get("/api/aprobaciones").status_code, 403)
        self.assertEqual(ref.post(f"/api/aprobaciones/{elegible}", json={}).status_code, 403)
        self.assertEqual(anonimo.post(f"/api/internal/aprobaciones/{elegible}").status_code, 401)
        candidatos = self.interno("/candidatos", "GET").text
        self.assertIn(f"{no_elegible} 2 1 1", candidatos)
        self.assertIn(f"{elegible} 15 1 1", candidatos)
        self.assertEqual(self.interno(f"/{no_elegible}").status_code, 409)
        self.assertEqual(self.estado(no_elegible), "pendiente")
        self.assertEqual(self.interno(f"/{elegible}").json, {"resultado":"aprobada"})
        admin = self.admin()
        lista = admin.get("/api/aprobaciones").json
        self.assertEqual([p["id"] for p in lista["pendientes"]], [no_elegible])
        self.assertEqual(
            admin.post(f"/api/aprobaciones/{no_elegible}", json={}, headers={"Origin":"https://otro.test"}).status_code,
            403,
        )
        self.assertEqual(admin.post(f"/api/aprobaciones/{no_elegible}", json={}).status_code, 200)
        self.assertEqual(self.cliente("manual@marketplace.test").get("/api/auth/yo").status_code, 200)
        self.assertEqual(self.sql("SELECT * FROM abonos_referido"), [])

    def test_referidos_abono_unico_bajo_aprobaciones_simultaneas(self):
        ref = self.cliente("referidor@marketplace.test")
        resumen = ref.post("/api/referidos/yo", json={}).json
        self.assertEqual(ref.post("/api/referidos/yo", json={}).json, resumen)
        self.assertEqual(resumen["centavos_usd"], 0)
        alta = {"nombre":"Nueva cuenta", "email":"nueva@marketplace.test", "password":self.password, "rol":"empresa"}
        with patch.object(rutas_auth.correo, "enviar", return_value=True):
            self.assertEqual(
                self.cliente().post("/api/auth/registro", json={**alta, "codigo_referido":"a" * 22}).status_code,
                400,
            )
            self.assertEqual(
                self.cliente().post("/api/auth/registro", json={**alta, "codigo_referido":resumen["codigo"]}).status_code,
                201,
            )
        vinculo = self.sql("SELECT * FROM vinculaciones_referido")[0]
        cuenta_id = vinculo["cuenta_id"]
        self.assertEqual(vinculo["referidor_id"], self.ref_id)
        self.assertEqual(self.sql("SELECT * FROM abonos_referido"), [])
        self.sql("UPDATE cuentas SET estado = 'suspendido' WHERE id = %s", (self.ref_id,))
        admin = self.admin()
        barrera = Barrier(2)

        def aprobar(accion):
            barrera.wait(timeout=10)
            return accion()

        with ThreadPoolExecutor(max_workers=2) as pool:
            manual = pool.submit(aprobar, lambda: admin.post(f"/api/aprobaciones/{cuenta_id}", json={}))
            auto = pool.submit(aprobar, lambda: self.interno(f"/{cuenta_id}"))
            respuestas = [manual.result(timeout=15), auto.result(timeout=15)]
        self.assertTrue(all(r.status_code == 200 for r in respuestas))
        self.assertCountEqual([r.json["resultado"] for r in respuestas], ["aprobada", "ya_aprobada"])
        for tabla in ("verificaciones_cuenta", "credenciales_api", "abonos_referido", "correos_bienvenida"):
            self.assertEqual(len(self.sql(f"SELECT cuenta_id FROM {tabla}")), 1)
        self.assertEqual(self.sql("SELECT centavos_usd FROM abonos_referido")[0]["centavos_usd"], 500)
        self.assertEqual(self.estado(cuenta_id), "activo")
        self.assertEqual(self.cliente(alta["email"]).get("/api/auth/yo").status_code, 200)
        pendiente = self.sql("SELECT secreto_cifrado FROM correos_bienvenida")[0]["secreto_cifrado"]
        clave = self.app.config["VERIFICACION_CIFRADOR"].decrypt(pendiente)
        self.assertNotIn(clave, pendiente)
        self.assertTrue(all(clave not in r.data for r in respuestas))
        self.assertNotIn(clave, admin.get("/api/aprobaciones").data)
        with patch.dict(self.app.config, {"SMTP_PORT": 1}), self.assertLogs("app.correo") as logs:
            self.assertEqual(self.interno("/correos").json, {"resultado": "pendiente"})
        self.assertNotIn(clave.decode(), "\n".join(logs.output))
        self.sql("UPDATE correos_bienvenida SET siguiente_en = UTC_TIMESTAMP(6)")
        self.assertEqual(self.interno("/correos").json, {"resultado": "enviado"})
        self.verificar_correo(alta["email"], clave)
        self.assertIsNone(self.sql("SELECT secreto_cifrado FROM correos_bienvenida")[0]["secreto_cifrado"])

    def test_fallo_de_persistencia_revierte_la_aprobacion(self):
        cuenta_id = self.cuenta("Fallará", "fallo@marketplace.test")
        self.cliente("referidor@marketplace.test").post("/api/referidos/yo", json={})
        self.sql(
            "INSERT INTO vinculaciones_referido (cuenta_id, referidor_id) VALUES (%s, %s)",
            (cuenta_id, self.ref_id),
        )
        ejecutar_real = verificacion.ejecutar

        def fallar(sql, params):
            if "INSERT INTO codigos_referido" in sql:
                raise RuntimeError("fallo ficticio de persistencia")
            return ejecutar_real(sql, params)

        with patch.object(verificacion, "ejecutar", side_effect=fallar), self.assertLogs(self.app.logger):
            respuesta = self.admin().post(f"/api/aprobaciones/{cuenta_id}", json={})
        self.assertEqual(respuesta.status_code, 500)
        self.assertEqual(self.estado(cuenta_id), "pendiente")
        for tabla in ("verificaciones_cuenta", "credenciales_api", "correos_bienvenida", "abonos_referido"):
            self.assertEqual(self.sql(f"SELECT cuenta_id FROM {tabla}"), [])

    def test_reintentos_agotados_y_entrega_real_en_mailpit(self):
        cuenta_id = self.cuenta("Correo de prueba", "correo-reintento@marketplace.test")
        admin = self.admin()
        self.assertEqual(admin.post(f"/api/aprobaciones/{cuenta_id}", json={}).status_code, 200)
        pendiente = self.sql("SELECT secreto_cifrado FROM correos_bienvenida")[0]["secreto_cifrado"]
        clave = self.app.config["VERIFICACION_CIFRADOR"].decrypt(pendiente)
        self.assertEqual(self.sql("SELECT verificador FROM credenciales_api")[0]["verificador"], sha256(clave).hexdigest())

        puerto = self.app.config["SMTP_PORT"]
        self.app.config["SMTP_PORT"] = 1
        try:
            for espera in (60, 300, 900):
                self.assertEqual(self.interno("/correos").json, {"resultado":"pendiente"})
                diferencia = self.sql(
                    "SELECT TIMESTAMPDIFF(SECOND, UTC_TIMESTAMP(6), siguiente_en) AS espera FROM correos_bienvenida"
                )[0]["espera"]
                self.assertTrue(espera - 5 <= diferencia <= espera)
                self.assertEqual(self.interno("/correos").json, {"resultado":"sin_pendientes"})
                self.sql("UPDATE correos_bienvenida SET siguiente_en = UTC_TIMESTAMP(6)")
            self.assertEqual(self.interno("/correos").json, {"resultado":"agotado"})
        finally:
            self.app.config["SMTP_PORT"] = puerto
        self.assertEqual(self.estado(cuenta_id), "activo")
        self.assertEqual(admin.post(f"/api/aprobaciones/{cuenta_id}/reenviar", json={}).status_code, 202)
        self.assertEqual(admin.post(f"/api/aprobaciones/{cuenta_id}/reenviar", json={}).status_code, 409)

        reservado, finalizar = Event(), Event()
        enviar_real = correos_verificacion.correo.enviar

        def esperar_envio(*args):
            reservado.set()
            if not finalizar.wait(timeout=10):
                raise RuntimeError("La prueba no liberó el envío")
            return enviar_real(*args)

        with patch.object(correos_verificacion.correo, "enviar", side_effect=esperar_envio):
            with ThreadPoolExecutor(max_workers=2) as pool:
                envio = pool.submit(self.interno, "/correos")
                try:
                    self.assertTrue(reservado.wait(timeout=10))
                    self.assertEqual(self.interno("/correos").json, {"resultado":"sin_pendientes"})
                finally:
                    finalizar.set()
                self.assertEqual(envio.result(timeout=10).json, {"resultado":"enviado"})
        self.assertIsNone(self.sql("SELECT secreto_cifrado FROM correos_bienvenida")[0]["secreto_cifrado"])
        self.verificar_correo("correo-reintento@marketplace.test", clave)

    def verificar_correo(self, destinatario, clave):
        mailpit = os.environ["MARKETPLACE_TEST_MAILPIT"]
        for _ in range(20):
            with urlopen(mailpit + "/api/v1/messages", timeout=5) as respuesta:
                encontrados = [
                    m for m in json.load(respuesta)["messages"]
                    if any(d["Address"] == destinatario for d in m["To"])
                ]
            if encontrados:
                break
            sleep(0.1)
        self.assertEqual(len(encontrados), 1)
        with urlopen(mailpit + "/view/" + encontrados[0]["ID"] + ".txt", timeout=5) as respuesta:
            self.assertTrue(clave in respuesta.read())

    def test_seed_verificacion_es_idempotente(self):
        antes = self.sql("SELECT * FROM cuentas ORDER BY id")
        entorno = {
            "ADMIN_EMAIL":"admin-semilla@marketplace.test",
            "ADMIN_PASSWORD":"admin-ficticio-semilla",
            "SEED_PASSWORD":self.password,
        }
        with patch.dict(os.environ, entorno):
            self.assertEqual(seed.main(), 0)
            primera = self.sql("SELECT * FROM cuentas ORDER BY id")
            vinculos = self.sql("SELECT * FROM vinculaciones_referido")
            self.assertEqual(seed.main(), 0)
        self.assertEqual(primera[:len(antes)], antes)
        self.assertEqual(self.sql("SELECT * FROM cuentas ORDER BY id"), primera)
        self.assertEqual(self.sql("SELECT * FROM vinculaciones_referido"), vinculos)
        self.assertEqual(len(vinculos), 1)
        self.assertEqual(self.sql("SELECT * FROM credenciales_api"), [])
