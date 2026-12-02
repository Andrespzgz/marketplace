"""Pruebas contra un servidor MySQL desechable habilitado explícitamente."""

import hashlib
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import mysql.connector

from app import create_app, rutas_auth, seed
from app.config import parametros_db
from app.contrasenas import ResultadoVerificacion, generar_hash, verificar_contrasena


@unittest.skipUnless(
    os.environ.get("MARKETPLACE_TEST_MYSQL") == "1",
    "Requiere un servidor MySQL desechable",
)
class IntegracionContrasenasTest(unittest.TestCase):
    email = "cuenta-legada@marketplace.test"
    password = "Contraseña sintética 1"

    def setUp(self):
        self.assertEqual(os.environ.get("MYSQL_DATABASE"), "marketplace_auth_test")
        self.assertTrue(os.environ.get("DB_HOST"))
        base = f"marketplace_auth_test_{uuid4().hex}"
        config = parametros_db()
        config.pop("database")
        with mysql.connector.connect(**config) as conn, conn.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE {base}")

        entorno = patch.dict(os.environ, {"CASO": "marketplace", "MYSQL_DATABASE": base})
        entorno.start()
        self.addCleanup(entorno.stop)
        esquema = Path(__file__).resolve().parents[2] / "database/init/01-esquema-base.sql"
        self.ejecutar(esquema.read_text(encoding="utf-8"))
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.cliente = self.app.test_client()

    def ejecutar(self, sql, parametros=()):
        with mysql.connector.connect(**parametros_db()) as conn:
            with conn.cursor(dictionary=True) as cursor:
                cursor.execute(sql, parametros)
                if cursor.with_rows:
                    return cursor.fetchall()
                conn.commit()

    def insertar(self, hash_almacenado, estado="activo"):
        self.ejecutar(
            "INSERT INTO cuentas (nombre, email, password_hash, rol, estado) "
            "VALUES (%s, %s, %s, %s, %s)",
            ("Cuenta existente", self.email, hash_almacenado, "empresa", estado),
        )

    def cuenta(self, email=None):
        filas = self.ejecutar("SELECT * FROM cuentas WHERE email = %s", (email or self.email,))
        return filas[0]

    def ingresar(self, password=None, email=None, cliente=None):
        return (cliente or self.cliente).post(
            "/api/auth/ingresar",
            json={"email": email or self.email, "password": password or self.password},
        )

    def hash_legado(self):
        return hashlib.md5(self.password.encode("utf-8")).hexdigest()

    def test_login_scrypt_no_reescribe_hash_y_devuelve_perfil_publico(self):
        self.insertar(generar_hash(self.password))
        anterior = self.cuenta()

        respuesta = self.ingresar()

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.json["usuario"],
            {campo: anterior[campo] for campo in ("id", "nombre", "email", "rol")},
        )
        self.assertEqual(self.cuenta(), anterior)
        self.assertEqual(self.cliente.get("/api/auth/yo").status_code, 200)

    def test_login_md5_migra_y_preserva_identidad_con_la_misma_clave(self):
        self.insertar(self.hash_legado())
        anterior = self.cuenta()

        self.assertEqual(self.ingresar().status_code, 200)
        vigente = self.cuenta()
        self.assertEqual(
            verificar_contrasena(self.password, vigente["password_hash"]),
            ResultadoVerificacion.VALIDA,
        )
        for campo in ("id", "nombre", "email", "rol", "estado", "creado_en"):
            self.assertEqual(vigente[campo], anterior[campo])
        self.assertEqual(self.ingresar(cliente=self.app.test_client()).status_code, 200)
        self.assertEqual(self.cuenta(), vigente)

    def test_contrasena_incorrecta_y_cuenta_pendiente_no_migran(self):
        self.insertar(self.hash_legado(), "pendiente")
        anterior = self.cuenta()
        self.assertEqual(self.ingresar(password="otra contraseña").status_code, 401)
        self.assertEqual(self.ingresar().status_code, 403)
        self.assertEqual(self.cliente.get("/api/auth/yo").status_code, 401)
        self.assertEqual(self.cuenta(), anterior)

    def test_dos_logins_legados_simultaneos_solo_persisten_un_hash(self):
        self.insertar(self.hash_legado())
        barrera = Barrier(2)
        actualizaciones = []
        actualizar_real = rutas_auth.actualizar

        def verificar_en_paralelo(password, almacenado):
            resultado = verificar_contrasena(password, almacenado)
            if resultado is ResultadoVerificacion.VALIDA_LEGADA:
                barrera.wait(timeout=15)
            return resultado

        def registrar_actualizacion(sql, parametros):
            filas = actualizar_real(sql, parametros)
            actualizaciones.append((filas, parametros[0]))
            return filas

        with (
            patch.object(rutas_auth, "verificar_contrasena", side_effect=verificar_en_paralelo),
            patch.object(rutas_auth, "actualizar", side_effect=registrar_actualizacion),
            ThreadPoolExecutor(max_workers=2) as grupo,
        ):
            solicitudes = [
                grupo.submit(self.ingresar, cliente=self.app.test_client()) for _ in range(2)
            ]
            for solicitud in solicitudes:
                self.assertEqual(solicitud.result(timeout=20).status_code, 200)
        self.assertEqual(sorted(filas for filas, _ in actualizaciones), [0, 1])
        hash_persistido = next(valor for filas, valor in actualizaciones if filas == 1)
        self.assertEqual(self.cuenta()["password_hash"], hash_persistido)

    def test_fallo_de_commit_no_emite_sesion_ni_persiste_la_migracion(self):
        self.insertar(self.hash_legado())
        anterior = self.cuenta()
        with patch.object(rutas_auth, "confirmar", side_effect=mysql.connector.OperationalError):
            with self.assertLogs(self.app.logger, level="ERROR"):
                self.assertEqual(self.ingresar().status_code, 503)
        self.assertEqual(self.cliente.get("/api/auth/yo").status_code, 401)
        self.assertEqual(self.cuenta(), anterior)

    def test_seed_crea_cinco_cuentas_scrypt_y_su_repeticion_conserva_filas(self):
        admin_email = "admin-sintetico@marketplace.test"
        admin_password = "Contraseña sintética de admin"
        self.assertEqual(self.ejecutar("SELECT id FROM cuentas"), [])
        with patch.dict(
            os.environ,
            {
                "ADMIN_EMAIL": admin_email,
                "ADMIN_PASSWORD": admin_password,
                "SEED_PASSWORD": self.password,
            },
        ):
            self.assertEqual(seed.main(), 0)
        filas = self.ejecutar("SELECT * FROM cuentas ORDER BY id")
        self.assertCountEqual(
            [fila["rol"] for fila in filas],
            ["admin", "desarrollador", "desarrollador", "empresa", "empresa"],
        )
        self.assertEqual(len({fila["password_hash"].split("$")[1] for fila in filas}), 5)
        for fila in filas:
            self.assertEqual(fila["estado"], "activo")
            password = admin_password if fila["email"] == admin_email else self.password
            self.assertEqual(
                verificar_contrasena(password, fila["password_hash"]),
                ResultadoVerificacion.VALIDA,
            )
            respuesta = self.ingresar(
                password=password, email=fila["email"], cliente=self.app.test_client()
            )
            self.assertEqual(respuesta.status_code, 200)

        with patch.dict(
            os.environ,
            {
                "ADMIN_EMAIL": admin_email,
                "ADMIN_PASSWORD": "otra clave",
                "SEED_PASSWORD": "otra clave",
            },
        ):
            self.assertEqual(seed.main(), 0)
        self.assertEqual(self.ejecutar("SELECT * FROM cuentas ORDER BY id"), filas)

    def test_seed_respeta_una_cuenta_legada_que_ya_existe(self):
        self.insertar(self.hash_legado(), "suspendido")
        anterior = self.cuenta()
        with patch.dict(
            os.environ,
            {
                "ADMIN_EMAIL": self.email,
                "ADMIN_PASSWORD": "otra clave",
                "SEED_PASSWORD": self.password,
            },
        ):
            self.assertEqual(seed.main(), 0)
        self.assertEqual(self.cuenta(), anterior)

    def test_registro_escribe_scrypt_para_ambos_roles_y_no_activa_cuentas(self):
        for rol in ("desarrollador", "empresa"):
            with self.subTest(rol=rol):
                email = f"alta-{rol}@marketplace.test"
                with patch.object(rutas_auth.correo, "enviar") as enviar:
                    respuesta = self.cliente.post(
                        "/api/auth/registro",
                        json={
                            "nombre": "Cuenta nueva",
                            "email": email,
                            "password": self.password,
                            "rol": rol,
                        },
                    )
                self.assertEqual(respuesta.status_code, 201)
                enviar.assert_called_once()
                anterior = self.cuenta(email)
                self.assertEqual((anterior["rol"], anterior["estado"]), (rol, "pendiente"))
                self.assertEqual(
                    verificar_contrasena(self.password, anterior["password_hash"]),
                    ResultadoVerificacion.VALIDA,
                )
                self.assertEqual(self.ingresar(email=email).status_code, 403)
                self.assertEqual(self.cliente.get("/api/auth/yo").status_code, 401)
                self.assertEqual(self.cuenta(email), anterior)
