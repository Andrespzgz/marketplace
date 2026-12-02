"""Operación compartida de aprobación y reglas de referidos."""

import re
from hashlib import sha256
from secrets import token_urlsafe

from flask import abort, current_app

from .db import actualizar, confirmar, consultar, ejecutar, revertir
from .validacion_cuentas import correo_valido

_CODIGO_REFERIDO = re.compile(r"[A-Za-z0-9_-]{22}")


def habilitada():
    return current_app.config["VERIFICACION_CIFRADOR"] is not None


def exigir_habilitada():
    if not habilitada():
        abort(404)


def criterios_perfil(cuenta):
    rol = current_app.config["CASO"]["roles"].get(cuenta["rol"], {})
    return len(cuenta["nombre"].strip()), correo_valido(cuenta["email"]), bool(rol.get("registro_publico"))


def buscar_referidor(codigo):
    if not habilitada() or not isinstance(codigo, str) or not _CODIGO_REFERIDO.fullmatch(codigo):
        abort(400, description="Código de referido inválido.")
    fila = consultar(
        """SELECT r.cuenta_id FROM codigos_referido r
           JOIN cuentas c ON c.id = r.cuenta_id
           WHERE r.codigo = %s AND c.estado = 'activo' FOR UPDATE""",
        (codigo,), uno=True,
    )
    if fila is None:
        abort(400, description="Código de referido inválido.")
    return fila["cuenta_id"]


def asegurar_codigo(cuenta_id):
    for _ in range(3):
        ejecutar(
            """INSERT INTO codigos_referido (cuenta_id, codigo) VALUES (%s, %s)
               ON DUPLICATE KEY UPDATE codigo = codigo""",
            (cuenta_id, token_urlsafe(16)),
        )
        fila = consultar(
            "SELECT codigo FROM codigos_referido WHERE cuenta_id = %s FOR UPDATE",
            (cuenta_id,), uno=True,
        )
        if fila:
            return fila["codigo"]
    raise RuntimeError("No se pudo asignar un código de referido.")


def resumen_referidos(cuenta_id):
    fila = consultar("SELECT id, estado FROM cuentas WHERE id = %s FOR UPDATE", (cuenta_id,), uno=True)
    if not fila or fila["estado"] != "activo":
        abort(401)
    codigo = asegurar_codigo(cuenta_id)
    saldo = consultar(
        """SELECT COALESCE(SUM(a.centavos_usd), 0) AS total FROM abonos_referido a
           JOIN vinculaciones_referido v ON v.cuenta_id = a.cuenta_id WHERE v.referidor_id = %s""",
        (cuenta_id,), uno=True,
    )
    confirmar()
    return {"codigo": codigo, "centavos_usd": int(saldo["total"])}


def aprobar(cuenta_id, *, administrador_id=None):
    """Activa una solicitud y persiste sus efectos como una sola unidad."""
    exigir_habilitada()
    actor = "robot" if administrador_id is None else "administrador"
    try:
        cuenta = consultar(
            "SELECT nombre, email, rol, estado FROM cuentas WHERE id = %s FOR UPDATE",
            (cuenta_id,), uno=True,
        )
        if cuenta is None:
            abort(404)
        if cuenta["estado"] != "pendiente":
            if consultar(
                "SELECT cuenta_id FROM verificaciones_cuenta WHERE cuenta_id = %s FOR UPDATE",
                (cuenta_id,), uno=True,
            ):
                confirmar()
                return "ya_aprobada"
            abort(409, description="La cuenta no está pendiente de aprobación.")
        if actor == "robot":
            longitud, correo, rol = criterios_perfil(cuenta)
            if longitud < 3 or not correo or not rol:
                abort(409, description="El perfil no cumple los criterios de aprobación automática.")

        actualizar("UPDATE cuentas SET estado = 'activo' WHERE id = %s", (cuenta_id,))
        ejecutar(
            """INSERT INTO verificaciones_cuenta
               (cuenta_id, actor, administrador_id, aprobada_en)
               VALUES (%s, %s, %s, UTC_TIMESTAMP(6))""",
            (cuenta_id, actor, administrador_id),
        )
        secreto = ("mp_" + token_urlsafe(32)).encode("ascii")
        ejecutar(
            "INSERT INTO credenciales_api (cuenta_id, verificador) VALUES (%s, %s)",
            (cuenta_id, sha256(secreto).hexdigest()),
        )
        ejecutar(
            """INSERT INTO correos_bienvenida (cuenta_id, secreto_cifrado, siguiente_en)
               VALUES (%s, %s, UTC_TIMESTAMP(6))""",
            (cuenta_id, current_app.config["VERIFICACION_CIFRADOR"].encrypt(secreto)),
        )
        ejecutar(
            """INSERT INTO abonos_referido (cuenta_id, centavos_usd, creado_en)
               SELECT cuenta_id, 500, UTC_TIMESTAMP(6) FROM vinculaciones_referido WHERE cuenta_id = %s""",
            (cuenta_id,),
        )
        asegurar_codigo(cuenta_id)
        confirmar()
    except Exception:
        revertir()
        raise
    return "aprobada"
