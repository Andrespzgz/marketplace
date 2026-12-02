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

    def datos_registro(self, **cambios):
        return {
            "nombre": "Cuenta nueva",
            "email": "alta@marketplace.test",
            "password": self.password,
            "rol": "empresa",
            **cambios,
        }

    def test_registro_rechaza_roles_no_publicos_y_datos_invalidos_antes_del_hash(self):
        casos = {
            "rol administrativo": self.datos_registro(rol="admin"),
            "rol desconocido": self.datos_registro(rol="desconocido"),
            "rol no textual": self.datos_registro(rol=["empresa"]),
            "objeto ausente": ["empresa"],
            "nombre ausente": {k: v for k, v in self.datos_registro().items() if k != "nombre"},
            "nombre vacío": self.datos_registro(nombre="   "),
            "nombre largo": self.datos_registro(nombre="a" * 121),
            "nombre no textual": self.datos_registro(nombre=42),
            "correo no textual": self.datos_registro(email=None),
            "correo inválido": self.datos_registro(email="alta@@marketplace.test"),
            "dominio inválido": self.datos_registro(email="alta@-marketplace.test"),
            "correo largo": self.datos_registro(email="a@" + ".".join(["b" * 63] * 4)),
            "contraseña no textual": self.datos_registro(password=123456),
            "contraseña corta": self.datos_registro(password="abcde"),
            "contraseña larga": self.datos_registro(password="a" * 257),
            "Unicode inválido": self.datos_registro(password="abcdef\ud800"),
        }
        with (
            patch.object(rutas_auth, "generar_hash") as generar,
            patch.object(rutas_auth.correo, "enviar") as enviar,
        ):
            for caso, datos in casos.items():
                with self.subTest(caso=caso):
                    respuesta = self.cliente.post("/api/auth/registro", json=datos)
                    self.assertEqual(respuesta.status_code, 400)
                    self.assertIn("error", respuesta.json)
            respuesta = self.cliente.post(
                "/api/auth/registro", data="{", content_type="application/json"
            )
            self.assertEqual(respuesta.status_code, 400)
        generar.assert_not_called()
        enviar.assert_not_called()
        self.assertEqual(self.ejecutar("SELECT id FROM cuentas"), [])

    def test_registro_normaliza_correo_y_preserva_exactamente_la_contrasena(self):
        password = "  frase sintética  "
        with patch.object(rutas_auth.correo, "enviar") as enviar:
            respuesta = self.cliente.post(
                "/api/auth/registro",
                data=self.datos_registro(
                    nombre="  Cuenta de prueba  ",
                    email="  Alta+Prueba@Marketplace.Test  ",
                    password=password,
                    estado="activo",
                ),
            )
        self.assertEqual(respuesta.status_code, 201)
        cuenta = self.cuenta("alta+prueba@marketplace.test")
        self.assertEqual(cuenta["nombre"], "Cuenta de prueba")
        self.assertEqual(cuenta["estado"], "pendiente")
        self.assertIs(
            verificar_contrasena(password, cuenta["password_hash"]),
            ResultadoVerificacion.VALIDA,
        )
        self.assertIs(
            verificar_contrasena(password.strip(), cuenta["password_hash"]),
            ResultadoVerificacion.INVALIDA,
        )
        enviar.assert_called_once_with(
            cuenta["email"],
            "Registro recibido",
            "Hola Cuenta de prueba. Su cuenta fue creada y quedó pendiente de aprobación.",
        )

    def test_registro_duplicado_conserva_la_cuenta_existente(self):
        self.insertar(self.hash_legado(), "suspendido")
        anterior = self.cuenta()
        with patch.object(rutas_auth.correo, "enviar") as enviar:
            respuesta = self.cliente.post(
                "/api/auth/registro",
                json=self.datos_registro(email=f" {self.email.upper()} "),
            )
        self.assertEqual(respuesta.status_code, 409)
        enviar.assert_not_called()
        self.assertEqual(self.cuenta(), anterior)

    def test_registros_simultaneos_confirman_una_sola_cuenta(self):
        barrera = Barrier(2)
        generar_hash_real = rutas_auth.generar_hash

        def generar_despues_de_consultar(password):
            barrera.wait(timeout=15)
            return generar_hash_real(password)

        def registrar(email):
            return self.app.test_client().post(
                "/api/auth/registro", json=self.datos_registro(email=email)
            )

        with (
            patch.object(rutas_auth, "generar_hash", side_effect=generar_despues_de_consultar),
            patch.object(rutas_auth.correo, "enviar") as enviar,
            ThreadPoolExecutor(max_workers=2) as grupo,
        ):
            solicitudes = [
                grupo.submit(registrar, email)
                for email in ("Alta@marketplace.test", " alta@Marketplace.Test ")
            ]
            respuestas = [solicitud.result(timeout=20) for solicitud in solicitudes]
        self.assertCountEqual([respuesta.status_code for respuesta in respuestas], [201, 409])
        filas = self.ejecutar("SELECT email, estado FROM cuentas")
        self.assertEqual(filas, [{"email": "alta@marketplace.test", "estado": "pendiente"}])
        enviar.assert_called_once()

    def test_registro_healthsync_conserva_sus_reglas_de_activacion(self):
        with patch.dict(os.environ, {"CASO": "healthsync"}):
            cliente = create_app().test_client()
        with patch.object(rutas_auth.correo, "enviar"):
            for rol, estado in (("paciente", "activo"), ("profesional", "pendiente")):
                with self.subTest(rol=rol):
                    email = f"{rol}@healthsync.test"
                    respuesta = cliente.post(
                        "/api/auth/registro", json=self.datos_registro(email=email, rol=rol)
                    )
                    self.assertEqual(respuesta.status_code, 201)
                    self.assertEqual(self.cuenta(email)["estado"], estado)
