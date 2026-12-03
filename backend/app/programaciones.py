"""Gestión transaccional y despacho de ejecuciones programadas."""
from flask import abort, current_app
from werkzeug.exceptions import HTTPException

from . import ejecuciones
from .db import actualizar, confirmar, consultar, ejecutar, revertir

MAX_ID = ejecuciones.MAX_ID
_PAUSAS = {
    401: "cuenta_inactiva",
    404: "agente_no_disponible",
    503: "proveedor_no_configurado",
}


def _entero(valor, nombre):
    if type(valor) is int:
        numero = valor
    elif isinstance(valor, str) and valor.isascii() and valor.isdigit() and len(valor) <= 20:
        numero = int(valor)
    else:
        abort(400, description=f"{nombre} inválido.")
    if not 0 < numero <= MAX_ID:
        abort(400, description=f"{nombre} inválido.")
    return numero


def _bloquear_cuenta(cuenta_id):
    cuenta = consultar(
        """SELECT id FROM cuentas WHERE id = %s AND estado = 'activo'
               AND rol IN ('desarrollador', 'empresa') FOR UPDATE""",
        (cuenta_id,), uno=True,
    )
    if cuenta is None:
        abort(401, description="La cuenta ya no está activa.")


def _fecha(valor):
    return valor.isoformat(timespec="milliseconds") + "Z" if valor else None


def _publicar(fila):
    return {
        "id": str(fila["id"]),
        "agente_id": str(fila["agente_id"]),
        "agente_nombre": fila["agente_nombre"],
        "precio_centavos": str(fila["precio_centavos"]),
        "tipo": fila["tipo"],
        "intervalo": fila["intervalo"],
        "umbral_centavos": str(fila["umbral_centavos"]) if fila["umbral_centavos"] is not None else None,
        "mensaje": fila["mensaje"],
        "estado": fila["estado"],
        "motivo_estado": fila["motivo_estado"],
        "proxima_ejecucion": _fecha(fila["proxima_ejecucion"]),
        "ultima_ejecucion": _fecha(fila["ultima_ejecucion"]),
        "ultimo_despacho_estado": fila["ultimo_despacho_estado"],
        "ultimo_despacho_motivo": fila["ultimo_despacho_motivo"],
        "ultima_ejecucion_id": str(fila["ultima_ejecucion_id"]) if fila["ultima_ejecucion_id"] else None,
        "estado_ultima_ejecucion": fila["estado_ultima_ejecucion"],
        "motivo_fallo_ultima_ejecucion": fila["motivo_fallo_ultima_ejecucion"],
    }


def listar(cuenta_id):
    _bloquear_cuenta(cuenta_id)
    filas = consultar(
        """SELECT p.id, p.agente_id, a.nombre AS agente_nombre, a.precio_centavos,
                  p.tipo, p.intervalo, p.umbral_centavos, p.mensaje, p.estado, p.motivo_estado,
                  p.proxima_ejecucion, p.ultima_ejecucion, d.estado AS ultimo_despacho_estado,
                  d.motivo AS ultimo_despacho_motivo, d.ejecucion_id AS ultima_ejecucion_id,
                  e.estado AS estado_ultima_ejecucion,
                  e.motivo_fallo AS motivo_fallo_ultima_ejecucion
           FROM programaciones_agentes p
           JOIN agentes a ON a.id = p.agente_id
           LEFT JOIN despachos_programados d
             ON d.id = (SELECT MAX(d2.id) FROM despachos_programados d2
                        WHERE d2.programacion_id = p.id)
           LEFT JOIN ejecuciones_agentes e ON e.id = d.ejecucion_id
           WHERE p.cuenta_id = %s ORDER BY p.id DESC""",
        (cuenta_id,),
    )
    confirmar()
    return [_publicar(fila) for fila in filas]


def crear(cuenta_id, datos):
    if not isinstance(datos, dict):
        abort(400, description="Datos de programación inválidos.")
    tipo = datos.get("tipo")
    campos = {"agente_id", "tipo", "mensaje", "intervalo"} if tipo == "recurrente" else {
        "agente_id", "tipo", "mensaje", "umbral_centavos"
    } if tipo == "condicional" else set()
    if not campos or set(datos) != campos:
        abort(400, description="Los campos de la programación no son válidos.")

    agente_id = _entero(datos["agente_id"], "Agente")
    mensaje = datos["mensaje"]
    if not isinstance(mensaje, str) or not 1 <= len(mensaje.strip()) <= 4000:
        abort(400, description="El mensaje debe tener entre 1 y 4000 caracteres.")
    mensaje = mensaje.strip()
    try:
        mensaje.encode("utf-8")
    except UnicodeEncodeError:
        abort(400, description="El mensaje no es texto Unicode válido.")

    intervalo = datos.get("intervalo")
    umbral = None
    if tipo == "recurrente" and (not isinstance(intervalo, str) or intervalo not in {"hora", "dia"}):
        abort(400, description="La frecuencia debe ser hora o día.")
    if tipo == "condicional":
        valor = datos["umbral_centavos"]
        if (not isinstance(valor, str) or not valor.isascii() or not valor.isdigit()
                or len(valor) > 20 or int(valor) > MAX_ID):
            abort(400, description="El umbral de saldo es inválido.")
        umbral = int(valor)

    try:
        _bloquear_cuenta(cuenta_id)
        agente = consultar(
            "SELECT id FROM agentes WHERE id = %s AND estado = 'aprobado' FOR SHARE",
            (agente_id,), uno=True,
        )
        if agente is None:
            abort(404, description="Agente no disponible.")
        unidad = {"hora": "HOUR", "dia": "DAY"}.get(intervalo)
        proxima = f"TIMESTAMPADD({unidad}, 1, UTC_TIMESTAMP(6))" if unidad else "NULL"
        identificador = ejecutar(
            f"""INSERT INTO programaciones_agentes
                    (cuenta_id, agente_id, tipo, intervalo, umbral_centavos, mensaje,
                     proxima_ejecucion, creada_en, actualizada_en)
                VALUES (%s, %s, %s, %s, %s, %s, {proxima}, UTC_TIMESTAMP(6), UTC_TIMESTAMP(6))""",
            (cuenta_id, agente_id, tipo, intervalo, umbral, mensaje),
        )
        confirmar()
        return identificador
    except Exception:
        revertir()
        raise


def cambiar_estado(cuenta_id, programacion_id, estado):
    if not isinstance(estado, str) or estado not in {"activa", "pausada", "cancelada"}:
        abort(400, description="Estado de programación inválido.")
    try:
        _bloquear_cuenta(cuenta_id)
        plan = consultar(
            """SELECT id, agente_id, tipo, intervalo, estado FROM programaciones_agentes
               WHERE id = %s AND cuenta_id = %s FOR UPDATE""",
            (programacion_id, cuenta_id), uno=True,
        )
        if plan is None:
            abort(404)
        if estado == "cancelada":
            if plan["estado"] == "cancelada":
                confirmar()
                return
            actualizar(
                """UPDATE programaciones_agentes SET estado = 'cancelada', motivo_estado = NULL,
                       actualizada_en = UTC_TIMESTAMP(6) WHERE id = %s""",
                (programacion_id,),
            )
            actualizar(
                """UPDATE despachos_programados SET estado = 'cancelado',
                       motivo = 'programacion_cancelada', finalizada_en = UTC_TIMESTAMP(6)
                   WHERE programacion_id = %s AND estado = 'pendiente'""",
                (programacion_id,),
            )
        elif estado == "pausada":
            if plan["estado"] != "activa":
                abort(409, description="Solo se pueden pausar programaciones activas.")
            actualizar(
                """UPDATE programaciones_agentes SET estado = 'pausada', motivo_estado = NULL,
                       actualizada_en = UTC_TIMESTAMP(6) WHERE id = %s""",
                (programacion_id,),
            )
            actualizar(
                """UPDATE despachos_programados SET estado = 'cancelado',
                       motivo = 'programacion_pausada', finalizada_en = UTC_TIMESTAMP(6)
                   WHERE programacion_id = %s AND estado = 'pendiente'""",
                (programacion_id,),
            )
        else:
            if plan["estado"] != "pausada":
                abort(409, description="Solo se pueden reanudar programaciones pausadas.")
            agente = consultar(
                "SELECT id FROM agentes WHERE id = %s AND estado = 'aprobado' FOR SHARE",
                (plan["agente_id"],), uno=True,
            )
            if agente is None:
                abort(409, description="El agente debe estar aprobado para reanudar la programación.")
            proxima = ""
            if plan["tipo"] == "recurrente":
                unidad = {"hora": "HOUR", "dia": "DAY"}[plan["intervalo"]]
                proxima = f", proxima_ejecucion = TIMESTAMPADD({unidad}, 1, UTC_TIMESTAMP(6))"
            actualizar(
                f"""UPDATE programaciones_agentes SET estado = 'activa', motivo_estado = NULL,
                        actualizada_en = UTC_TIMESTAMP(6){proxima} WHERE id = %s""",
                (programacion_id,),
            )
        confirmar()
    except Exception:
        revertir()
        raise


def _pausar_por_elegibilidad(plan, motivo):
    actualizar(
        """UPDATE programaciones_agentes SET estado = 'pausada', motivo_estado = %s,
               actualizada_en = UTC_TIMESTAMP(6) WHERE id = %s AND estado = 'activa'""",
        (motivo, plan["id"]),
    )


def _crear_despacho(plan, programada_para):
    ejecutar(
        """INSERT INTO despachos_programados
               (programacion_id, programada_para, creada_en)
           VALUES (%s, %s, UTC_TIMESTAMP(6))""",
        (plan["id"], programada_para),
    )


def _materializar(limite=20):
    try:
        recurrentes = consultar(
            """SELECT id, cuenta_id, agente_id, intervalo, proxima_ejecucion FROM programaciones_agentes
               WHERE estado = 'activa' AND tipo = 'recurrente'
                     AND proxima_ejecucion <= UTC_TIMESTAMP(6)
               ORDER BY proxima_ejecucion, id LIMIT %s FOR UPDATE SKIP LOCKED""",
            (limite,),
        )
        condicionales = consultar(
            """SELECT id, cuenta_id, agente_id, umbral_centavos FROM programaciones_agentes
               WHERE estado = 'activa' AND tipo = 'condicional'
                 AND (evaluada_en IS NULL OR evaluada_en <=
                      TIMESTAMPADD(SECOND, -1, UTC_TIMESTAMP(6)))
               ORDER BY evaluada_en, id LIMIT %s FOR UPDATE SKIP LOCKED""",
            (limite,),
        )
        for es_recurrente, planes in ((True, recurrentes), (False, condicionales)):
            for plan in planes:
                cuenta = consultar(
                    "SELECT id FROM cuentas WHERE id = %s AND estado = 'activo' FOR UPDATE",
                    (plan["cuenta_id"],), uno=True,
                )
                if cuenta is None:
                    _pausar_por_elegibilidad(plan, "cuenta_inactiva")
                    continue
                agente = consultar(
                    "SELECT precio_centavos FROM agentes WHERE id = %s AND estado = 'aprobado' FOR SHARE",
                    (plan["agente_id"],), uno=True,
                )
                if agente is None:
                    _pausar_por_elegibilidad(plan, "agente_no_disponible")
                    continue
                saldo = ejecuciones.saldo_disponible(plan["cuenta_id"])
                precio = int(agente["precio_centavos"])
                if es_recurrente:
                    if saldo < precio:
                        _pausar_por_elegibilidad(plan, "saldo_insuficiente")
                        continue
                    _crear_despacho(plan, plan["proxima_ejecucion"])
                    unidad = {"hora": "HOUR", "dia": "DAY"}[plan["intervalo"]]
                    actualizar(
                        f"""UPDATE programaciones_agentes SET ultima_ejecucion = proxima_ejecucion,
                               proxima_ejecucion = TIMESTAMPADD({unidad}, 1, UTC_TIMESTAMP(6)),
                               actualizada_en = UTC_TIMESTAMP(6) WHERE id = %s""",
                        (plan["id"],),
                    )
                elif saldo > int(plan["umbral_centavos"]) and saldo >= precio:
                    ahora = consultar("SELECT UTC_TIMESTAMP(6) AS ahora", uno=True)["ahora"]
                    _crear_despacho(plan, ahora)
                    actualizar(
                        """UPDATE programaciones_agentes SET estado = 'completada',
                               ultima_ejecucion = UTC_TIMESTAMP(6), actualizada_en = UTC_TIMESTAMP(6)
                           WHERE id = %s AND estado = 'activa'""",
                        (plan["id"],),
                    )
                else:
                    actualizar(
                        "UPDATE programaciones_agentes SET evaluada_en = UTC_TIMESTAMP(6) WHERE id = %s",
                        (plan["id"],),
                    )
        confirmar()
    except Exception:
        revertir()
        raise


def _reclamar():
    try:
        despacho = consultar(
            """SELECT d.id, d.programacion_id, p.cuenta_id, p.agente_id, p.mensaje,
                      p.estado AS estado_programacion
               FROM despachos_programados d
               JOIN programaciones_agentes p ON p.id = d.programacion_id
               WHERE d.estado = 'pendiente'
                  OR (d.estado = 'procesando' AND d.lease_hasta <= UTC_TIMESTAMP(6))
               ORDER BY d.id LIMIT 1 FOR UPDATE SKIP LOCKED""",
            uno=True,
        )
        if despacho is None:
            confirmar()
            return None
        if despacho["estado_programacion"] in {"pausada", "cancelada"}:
            actualizar(
                """UPDATE despachos_programados SET estado = 'cancelado',
                       motivo = 'programacion_detenida', finalizada_en = UTC_TIMESTAMP(6)
                   WHERE id = %s""",
                (despacho["id"],),
            )
            confirmar()
            return None
        actualizar(
            """UPDATE despachos_programados SET estado = 'procesando',
                   lease_hasta = TIMESTAMPADD(SECOND, 30, UTC_TIMESTAMP(6))
               WHERE id = %s""",
            (despacho["id"],),
        )
        confirmar()
        return despacho
    except Exception:
        revertir()
        raise


def _finalizar(despacho, estado, *, ejecucion_id=None, motivo=None, pausa=None):
    try:
        actualizar(
            """UPDATE despachos_programados SET estado = %s, lease_hasta = NULL,
                   ejecucion_id = %s, motivo = %s, finalizada_en = UTC_TIMESTAMP(6)
               WHERE id = %s AND estado = 'procesando'""",
            (estado, ejecucion_id, motivo, despacho["id"]),
        )
        if pausa:
            actualizar(
                """UPDATE programaciones_agentes SET estado = 'pausada', motivo_estado = %s,
                       actualizada_en = UTC_TIMESTAMP(6)
                   WHERE id = %s AND estado IN ('activa', 'completada')""",
                (pausa, despacho["programacion_id"]),
            )
        confirmar()
    except Exception:
        revertir()
        raise


def despachar_siguiente():
    _materializar()
    despacho = _reclamar()
    if despacho is None:
        return {"resultado": "sin_pendientes"}
    clave = f"programacion-{despacho['programacion_id']}-despacho-{despacho['id']}"
    try:
        fila = ejecuciones.ejecutar_invocacion(
            despacho["cuenta_id"], despacho["agente_id"], clave,
            {"mensaje": despacho["mensaje"]},
        )
    except ejecuciones.SaldoInsuficiente:
        _finalizar(
            despacho, "fallido", motivo="saldo_insuficiente", pausa="saldo_insuficiente",
        )
        return {"despacho_id": str(despacho["id"]), "estado": "fallido", "motivo": "saldo_insuficiente"}
    except HTTPException as error:
        motivo = _PAUSAS.get(error.code, "error_despacho")
        _finalizar(despacho, "fallido", motivo=motivo, pausa=motivo)
        current_app.logger.warning(
            "No se admitió el despacho programado %s: HTTP %s", despacho["id"], error.code,
        )
        return {"despacho_id": str(despacho["id"]), "estado": "fallido", "motivo": motivo}
    _finalizar(despacho, "terminado", ejecucion_id=fila["id"])
    return {
        "despacho_id": str(despacho["id"]),
        "ejecucion_id": str(fila["id"]),
        "estado": fila["estado"],
    }
