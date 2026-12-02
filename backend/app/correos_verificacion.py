"""Entrega y reintento de credenciales después de confirmar la aprobación."""

from secrets import token_hex

from cryptography.fernet import InvalidToken
from flask import abort, current_app

from . import correo
from .db import actualizar, confirmar, consultar

_ESPERAS = (60, 300, 900)


def _reservar():
    fila = consultar(
        """SELECT b.cuenta_id, b.secreto_cifrado, b.intentos, c.email FROM correos_bienvenida b
           JOIN cuentas c ON c.id = b.cuenta_id
           WHERE b.estado = 'pendiente' AND b.siguiente_en <= UTC_TIMESTAMP(6)
             AND (b.reserva_hasta IS NULL OR b.reserva_hasta <= UTC_TIMESTAMP(6))
           ORDER BY b.siguiente_en, b.cuenta_id LIMIT 1 FOR UPDATE SKIP LOCKED""",
        uno=True,
    )
    if fila:
        fila["reserva"] = token_hex(16)
        actualizar(
            """UPDATE correos_bienvenida SET reserva = %s,
               reserva_hasta = DATE_ADD(UTC_TIMESTAMP(6), INTERVAL 120 SECOND)
               WHERE cuenta_id = %s""",
            (fila["reserva"], fila["cuenta_id"]),
        )
    confirmar()
    return fila


def procesar_uno():
    fila = _reservar()
    if not fila:
        return "sin_pendientes"
    try:
        clave = current_app.config["VERIFICACION_CIFRADOR"].decrypt(fila["secreto_cifrado"])
        enviado = correo.enviar(
            fila["email"], "Bienvenido a AI Agent Marketplace",
            "Tu cuenta ya está activa. Tu credencial de API es: " + clave.decode("ascii"),
        )
    except InvalidToken:
        current_app.logger.error("No se pudo descifrar una credencial pendiente de entrega.")
        enviado = False

    intento = fila["intentos"] + 1
    if enviado:
        estado, espera = "enviado", 0
    elif intento <= len(_ESPERAS):
        estado, espera = "pendiente", _ESPERAS[intento - 1]
    else:
        estado, espera = "agotado", 0
    filas = actualizar(
        """UPDATE correos_bienvenida
           SET estado = %s, intentos = %s, siguiente_en = DATE_ADD(UTC_TIMESTAMP(6), INTERVAL %s SECOND),
               secreto_cifrado = %s, reserva = NULL, reserva_hasta = NULL
           WHERE cuenta_id = %s AND reserva = %s""",
        (estado, intento, espera, None if enviado else fila["secreto_cifrado"],
         fila["cuenta_id"], fila["reserva"]),
    )
    confirmar()
    return estado if filas else "reserva_vencida"


def reintentar_agotado(cuenta_id):
    filas = actualizar(
        """UPDATE correos_bienvenida
           SET estado = 'pendiente', intentos = %s, siguiente_en = UTC_TIMESTAMP(6)
           WHERE cuenta_id = %s AND estado = 'agotado'""",
        (len(_ESPERAS), cuenta_id),
    )
    confirmar()
    if not filas:
        abort(409, description="El correo no está agotado o ya se solicitó el reenvío.")
