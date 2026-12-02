"""Pruebas contra un servidor MySQL desechable habilitado explícitamente."""

import hashlib
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import mysql.connector

from app import create_app, limite_login, rutas_auth, seed
from app.config import parametros_db
from app.contrasenas import ResultadoVerificacion, generar_hash, verificar_contrasena


@unittest.skipUnless(
    os.environ.get("MARKETPLACE_TEST_MYSQL") == "1",
    "Requiere un servidor MySQL desechable",
)
class IntegracionContrasenasTest(unittest.TestCase):
    email = "cuenta-legada@marketplace.test"
    password = "Contraseña sintética 1"
    origen = "http://127.0.0.1:8080"

    def setUp(self):
        self.assertEqual(os.environ.get("MYSQL_DATABASE"), "marketplace_auth_test")
        self.assertTrue(os.environ.get("DB_HOST"))
        base = f"marketplace_auth_test_{uuid4().hex}"
        config = parametros_db()
        config.pop("database")
        with mysql.connector.connect(**config) as conn, conn.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE {base}")

        temporal = TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        entorno = patch.dict(
            os.environ,
            {
                "CASO": "marketplace",
                "MYSQL_DATABASE": base,
                "SECRET_KEY": "clave-sintetica-de-pruebas-de-sesion-41",
                "APP_ALLOWED_ORIGINS": "http://127.0.0.1:8080,http://127.0.0.1:5173",
                "LOGIN_LIMIT_DB": str(Path(temporal.name) / "login.sqlite3"),
                "LOGIN_TRUSTED_PROXY": "",
            },
        )
        entorno.start()
        self.addCleanup(entorno.stop)
        esquema = Path(__file__).resolve().parents[2] / "database/init/01-esquema-base.sql"
        self.ejecutar(esquema.read_text(encoding="utf-8"))
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.cliente = self.nuevo_cliente()

    def nuevo_cliente(self, app=None):
        cliente = (app if app is not None else self.app).test_client()
        cliente.environ_base["HTTP_ORIGIN"] = self.origen
        return cliente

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
        self.assertEqual(self.ingresar(cliente=self.nuevo_cliente()).status_code, 200)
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
                grupo.submit(self.ingresar, cliente=self.nuevo_cliente()) for _ in range(2)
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
                password=password, email=fila["email"], cliente=self.nuevo_cliente()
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
                json=self.datos_registro(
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
            return self.nuevo_cliente().post(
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
            cliente = self.nuevo_cliente(create_app())
        with patch.object(rutas_auth.correo, "enviar"):
            for rol, estado in (("paciente", "activo"), ("profesional", "pendiente")):
                with self.subTest(rol=rol):
                    email = f"{rol}@healthsync.test"
                    respuesta = cliente.post(
                        "/api/auth/registro", json=self.datos_registro(email=email, rol=rol)
                    )
                    self.assertEqual(respuesta.status_code, 201)
                    self.assertEqual(self.cuenta(email)["estado"], estado)

    def test_cierre_exige_post_y_origen_y_limpia_cookie(self):
        self.insertar(generar_hash(self.password))
        with self.cliente.session_transaction() as sesion:
            sesion["rol_anterior"] = "dato legado"
        respuesta = self.ingresar()
        self.assertEqual(respuesta.status_code, 200)
        cookie = self.cliente.get_cookie("sesion")
        self.assertTrue(cookie.http_only)
        self.assertEqual(cookie.same_site, "Lax")
        self.assertFalse(cookie.secure)
        self.assertAlmostEqual((cookie.expires - datetime.now(UTC)).total_seconds(), 28800, delta=5)
        self.assertEqual(self.app.permanent_session_lifetime.total_seconds(), 28800)
        with self.cliente.session_transaction() as sesion:
            self.assertNotIn("rol_anterior", sesion)

        por_get = self.cliente.get("/api/auth/salir")
        self.assertEqual(por_get.status_code, 405)
        self.assertIn("POST", por_get.headers["Allow"])
        self.cliente.environ_base.pop("HTTP_ORIGIN")
        self.assertEqual(self.cliente.post("/api/auth/salir", json={}).status_code, 403)
        rechazo = self.cliente.post(
            "/api/auth/salir", json={}, headers={"Origin": "https://otro.test"}
        )
        self.assertEqual(rechazo.status_code, 403)
        self.assertNotIn("Access-Control-Allow-Origin", rechazo.headers)
        self.assertEqual(self.cliente.get("/api/auth/yo").status_code, 200)

        cierre = self.cliente.post("/api/auth/salir", json={}, headers={"Origin": self.origen})
        self.assertEqual(cierre.status_code, 200)
        self.assertIsNone(self.cliente.get_cookie("sesion"))
        self.assertEqual(self.cliente.get("/api/auth/yo").status_code, 401)

    def test_escrituras_web_rechazan_origen_ajeno_y_formularios(self):
        self.insertar(generar_hash(self.password))
        cuenta = self.cuenta()
        credenciales = {"email": self.email, "password": self.password}
        origen_ajeno = {"Origin": "https://otro.test"}
        self.assertEqual(
            self.cliente.post("/api/auth/ingresar", json=credenciales, headers=origen_ajeno).status_code,
            403,
        )
        self.assertEqual(
            self.cliente.post(
                "/api/auth/registro", json=self.datos_registro(), headers=origen_ajeno
            ).status_code,
            403,
        )
        self.assertEqual(
            self.cliente.post("/api/auth/registro", data=self.datos_registro()).status_code,
            415,
        )
        self.assertEqual(self.ingresar().status_code, 200)
        perfil = f"/api/cuentas/{cuenta['id']}"
        self.assertEqual(
            self.cliente.put(perfil, json={"nombre": "Otro nombre"}, headers=origen_ajeno).status_code,
            403,
        )
        self.assertEqual(self.cuenta(), cuenta)
        self.assertEqual(
            self.cliente.put(
                perfil, json={"nombre": "Nombre por Vite"},
                headers={"Origin": "http://127.0.0.1:5173"},
            ).status_code,
            200,
        )

    def test_configuracion_https_emite_cookie_secure_y_exige_secreto(self):
        self.insertar(generar_hash(self.password))
        origen = "https://marketplace.test"
        with patch.dict(os.environ, {"APP_ALLOWED_ORIGINS": origen}):
            cliente = create_app().test_client()
        respuesta = cliente.post(
            "/api/auth/ingresar",
            base_url=origen,
            headers={"Origin": origen},
            json={"email": self.email, "password": self.password},
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(cliente.get_cookie("sesion", domain="marketplace.test").secure)
        with patch.dict(os.environ, {"SECRET_KEY": "plantilla-secreta"}):
            with self.assertRaisesRegex(RuntimeError, "SECRET_KEY"):
                create_app()

    def test_limite_de_cuerpo_en_el_borde_y_sin_content_length(self):
        ruta = "/api/auth/salir"
        limite = 32 * 1024
        exacto = b"{}" + b" " * (limite - 2)
        for cuerpo, estado in ((exacto, 200), (exacto + b" ", 413)):
            with self.subTest(bytes=len(cuerpo)):
                respuesta = self.cliente.post(ruta, data=cuerpo, content_type="application/json")
                self.assertEqual(respuesta.status_code, estado)
                respuesta = self.cliente.post(
                    ruta,
                    content_type="application/json",
                    environ_overrides={
                        "CONTENT_LENGTH": None,
                        "HTTP_TRANSFER_ENCODING": "chunked",
                        "wsgi.input_terminated": True,
                        "wsgi.input": BytesIO(cuerpo),
                    },
                )
                self.assertEqual(respuesta.status_code, estado)

    def test_cupo_login_compartido_por_direccion_y_renovado_al_minuto(self):
        segunda_app = create_app()
        otro_proceso = self.nuevo_cliente(segunda_app)
        destino = "/api/auth/ingresar"
        datos = {"email": "ficticio@marketplace.test", "password": self.password}
        with patch.object(limite_login, "time", return_value=1000) as reloj:
            for i in range(10):
                cliente = self.cliente if i % 2 == 0 else otro_proceso
                respuesta = cliente.post(
                    destino, json=datos, headers={"X-Real-IP": f"192.0.2.{i + 1}"}
                )
                self.assertEqual(respuesta.status_code, 401)
            respuesta = otro_proceso.post(destino, json=datos)
            self.assertEqual(respuesta.status_code, 429)
            self.assertEqual(respuesta.headers["Retry-After"], "60")
            independiente = self.cliente.post(
                destino, json=datos, environ_overrides={"REMOTE_ADDR": "192.0.2.30"}
            )
            self.assertEqual(independiente.status_code, 401)
            reloj.return_value = 1060
            self.assertEqual(otro_proceso.post(destino, json=datos).status_code, 401)

    def test_errores_inesperados_solo_detallan_el_fallo_en_logs(self):
        detalle = "marcador interno ficticio"
        with (
            patch.object(rutas_auth, "consultar", side_effect=RuntimeError(detalle)),
            self.assertLogs(self.app.logger, level="ERROR") as logs,
        ):
            respuesta = self.ingresar()
        self.assertEqual(respuesta.status_code, 500)
        self.assertEqual(respuesta.json, {"error": "Ocurrió un error interno."})
        self.assertIn(detalle, "\n".join(logs.output))

    def test_la_ip_reenviada_solo_se_acepta_del_proxy_configurado(self):
        proxy = [(2, 1, 6, "", ("192.0.2.1", 0))]
        with patch.object(limite_login.socket, "getaddrinfo", return_value=proxy):
            self.assertEqual(
                limite_login.ip_cliente("192.0.2.1", "198.51.100.1", "web"),
                "198.51.100.1",
            )
            self.assertEqual(
                limite_login.ip_cliente("192.0.2.2", "198.51.100.1", "web"),
                "192.0.2.2",
            )
