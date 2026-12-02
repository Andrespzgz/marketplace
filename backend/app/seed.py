"""Datos semilla. Se ejecuta una vez en cada arranque (servicio "seed").

Crea la cuenta de administrador (ADMIN_EMAIL / ADMIN_PASSWORD) y las cuentas
de prueba de casos/<caso>/caso.json, todas con SEED_PASSWORD. Si una cuenta ya
existe, no la modifica.

Agregue al final de main() los datos semilla de sus propios módulos
(saldos iniciales, agentes del catálogo, métricas de ejemplo...).
"""
import os
import sys
import time
from secrets import token_urlsafe

import mysql.connector

from .config import cargar_caso, parametros_db
from .contrasenas import generar_hash


def conectar(intentos: int = 30):
    for intento in range(1, intentos + 1):
        try:
            return mysql.connector.connect(**parametros_db(), autocommit=False)
        except mysql.connector.Error as error:
            print(f"[seed] Base de datos no disponible (intento {intento}): {error}", flush=True)
            time.sleep(2)
    raise SystemExit("[seed] No fue posible conectarse a la base de datos.")


def crear_cuenta(cursor, nombre: str, email: str, password: str, rol: str, estado="activo") -> bool:
    cursor.execute("SELECT id FROM cuentas WHERE email = %s", (email.lower(),))
    if cursor.fetchone():
        return False
    cursor.execute(
        "INSERT INTO cuentas (nombre, email, password_hash, rol, estado) VALUES (%s, %s, %s, %s, %s)",
        (nombre, email.lower(), generar_hash(password), rol, estado),
    )
    return True


def sembrar_verificacion(cursor, password):
    correo_referidor = "auditoria-referidor@marketplace.test"
    creadas = int(crear_cuenta(cursor, "Referidor de auditoría", correo_referidor, password, "empresa"))
    cursor.execute("SELECT id, estado FROM cuentas WHERE email = %s", (correo_referidor,))
    referidor_id, estado = cursor.fetchone()
    if estado == "activo":
        cursor.execute("SELECT codigo FROM codigos_referido WHERE cuenta_id = %s", (referidor_id,))
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO codigos_referido (cuenta_id, codigo) VALUES (%s, %s)",
                (referidor_id, token_urlsafe(16)),
            )

    creadas += crear_cuenta(
        cursor, "Caso automático", "auditoria-robot@marketplace.test", password, "desarrollador", "pendiente"
    )
    manual = crear_cuenta(
        cursor, "Li", "auditoria-manual@marketplace.test", password, "empresa", "pendiente"
    )
    if manual and estado == "activo":
        cursor.execute(
            "INSERT INTO vinculaciones_referido (cuenta_id, referidor_id) VALUES (%s, %s)",
            (cursor.lastrowid, referidor_id),
        )
    return creadas + manual


def main() -> int:
    caso = cargar_caso()
    seed_password = os.environ.get("SEED_PASSWORD", "prueba123")

    conn = conectar()
    cursor = conn.cursor()
    try:
        creadas = 0
        creadas += crear_cuenta(
            cursor,
            "Administrador",
            os.environ.get("ADMIN_EMAIL", "admin@plantilla.test"),
            os.environ.get("ADMIN_PASSWORD", "admin123"),
            "admin",
        )
        for cuenta in caso.get("cuentas_prueba", []):
            creadas += crear_cuenta(cursor, cuenta["nombre"], cuenta["email"], seed_password, cuenta["rol"])

        if caso["clave"] == "marketplace" and os.environ.get("MARKETPLACE_VERIFICATION_KEY", "").strip():
            creadas += sembrar_verificacion(cursor, seed_password)

        conn.commit()
        print(f"[seed] Caso '{caso['clave']}': {creadas} cuenta(s) nueva(s).", flush=True)
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
