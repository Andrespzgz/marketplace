"""Admisión, reservas y cierre transaccional de ejecuciones."""
import json
import re
from hashlib import sha256

from flask import abort
from werkzeug.exceptions import HTTPException

from . import proveedor_ejecuciones
from .db import actualizar, confirmar, consultar, ejecutar, revertir

RESERVA_SEGUNDOS = 60
MAX_ID = (1 << 64) - 1
_CLAVE = re.compile(r"[!-~]{1,128}\Z")
_CAMPOS = """id, cuenta_id, agente_id, agente_nombre, agente_version, precio_centavos,
              modelo_declarado, modelo_efectivo, proveedor, estado, creada_en, reserva_hasta,
              finalizada_en, resultado, resultado_resumen, motivo_fallo, cobro_centavos"""


class SaldoInsuficiente(HTTPException):
    code = 402
    description = "Saldo insuficiente."


def validar_invocacion(agente_id, clave, datos):
    if not 0 < agente_id <= MAX_ID:
        abort(404, description="Agente no disponible.")
    if not _CLAVE.fullmatch(clave):
        abort(400, description="Idempotency-Key debe tener entre 1 y 128 caracteres ASCII visibles.")
    if not isinstance(datos, dict) or set(datos) != {"mensaje"} or not isinstance(datos["mensaje"], str):
        abort(400, description="Envía un mensaje de texto.")
    mensaje = datos["mensaje"].strip()
    if not 1 <= len(mensaje) <= 4000:
        abort(400, description="El mensaje debe tener entre 1 y 4000 caracteres.")
    try:
        contenido = json.dumps([agente_id, mensaje], ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        abort(400, description="El mensaje no es texto Unicode válido.")
    return mensaje, sha256(contenido).digest()


def _expirar(cuenta_id, ejecucion_id):
    return actualizar(
        """UPDATE ejecuciones_agentes SET estado = 'fallida',
              motivo_fallo = 'reserva_vencida', finalizada_en = UTC_TIMESTAMP(6)
           WHERE id = %s AND cuenta_id = %s AND estado = 'pendiente'
                 AND reserva_hasta <= UTC_TIMESTAMP(6)""",
        (ejecucion_id, cuenta_id),
    )


def recuperar_vencidas():
    try:
        vencidas = consultar(
            """SELECT id, cuenta_id FROM ejecuciones_agentes
               WHERE estado = 'pendiente' AND reserva_hasta <= UTC_TIMESTAMP(6)
               ORDER BY reserva_hasta, id LIMIT 100"""
        )
        confirmar()
        total = 0
        for fila in vencidas:
            consultar("SELECT id FROM cuentas WHERE id = %s FOR UPDATE", (fila["cuenta_id"],), uno=True)
            total += _expirar(fila["cuenta_id"], fila["id"])
            confirmar()
        return total
    except Exception:
        revertir()
        raise


def _saldo(cuenta_id):
    ingreso = consultar(
        """SELECT COALESCE(SUM(a.centavos_usd), 0) AS total
           FROM abonos_referido a JOIN vinculaciones_referido r ON r.cuenta_id = a.cuenta_id
           WHERE r.referidor_id = %s""",
        (cuenta_id,), uno=True,
    )
    gasto = consultar(
        """SELECT COALESCE(SUM(CASE WHEN estado = 'pendiente' THEN precio_centavos
                               ELSE cobro_centavos END), 0) AS total
           FROM ejecuciones_agentes
           WHERE cuenta_id = %s AND (estado = 'exitosa'
                OR (estado = 'pendiente' AND reserva_hasta > UTC_TIMESTAMP(6)))""",
        (cuenta_id,), uno=True,
    )
    return int(ingreso["total"]) - int(gasto["total"])


def saldo_disponible(cuenta_id):
    return _saldo(cuenta_id)


def _leer(cuenta_id, ejecucion_id):
    return consultar(
        f"SELECT {_CAMPOS} FROM ejecuciones_agentes WHERE cuenta_id = %s AND id = %s",
        (cuenta_id, ejecucion_id), uno=True,
    )


def _bloquear_cuenta_activa(cuenta_id):
    cuenta = consultar(
        "SELECT id FROM cuentas WHERE id = %s AND estado = 'activo' FOR UPDATE",
        (cuenta_id,), uno=True,
    )
    if cuenta is None:
        abort(401, description="Credencial de Marketplace inválida.")


def preparar(cuenta_id, agente_id):
    try:
        _bloquear_cuenta_activa(cuenta_id)
        agente = consultar(
            "SELECT nombre, precio_centavos FROM agentes WHERE id = %s AND estado = 'aprobado'",
            (agente_id,), uno=True,
        )
        if agente is None:
            abort(404, description="Agente no disponible.")
        saldo = _saldo(cuenta_id)
        confirmar()
        return agente, saldo
    except Exception:
        revertir()
        raise


def admitir(cuenta_id, agente_id, clave, huella, resolver_modelo, *, precio_confirmado=None):
    """Devuelve la invocación y si este proceso es el único autorizado a enviarla."""
    try:
        # La cuenta serializa reservas y débitos, pero no permanece bloqueada al invocar.
        _bloquear_cuenta_activa(cuenta_id)
        existente = consultar(
            f"SELECT {_CAMPOS}, huella_solicitud FROM ejecuciones_agentes "
            "WHERE cuenta_id = %s AND clave_idempotencia = %s",
            (cuenta_id, clave.encode("ascii")), uno=True,
        )
        if existente is not None:
            if existente.pop("huella_solicitud") != huella:
                abort(409, description="La clave de idempotencia ya se usó con otros datos.")
            if existente["estado"] == "pendiente" and _expirar(cuenta_id, existente["id"]):
                existente = _leer(cuenta_id, existente["id"])
            confirmar()
            return existente, False

        agente = consultar(
            """SELECT nombre, version, precio_centavos, modelo FROM agentes
               WHERE id = %s AND estado = 'aprobado' FOR SHARE""",
            (agente_id,), uno=True,
        )
        if agente is None:
            abort(404, description="Agente no disponible.")
        if precio_confirmado is not None and agente["precio_centavos"] != precio_confirmado:
            abort(409, description="El precio cambió. Vuelve a abrir el agente para confirmar el nuevo importe.")
        if agente["precio_centavos"] > _saldo(cuenta_id):
            raise SaldoInsuficiente()
        proveedor, modelo = resolver_modelo(agente["modelo"])
        ejecucion_id = ejecutar(
            """INSERT INTO ejecuciones_agentes
               (cuenta_id, agente_id, agente_nombre, agente_version, precio_centavos, modelo_declarado,
                modelo_efectivo, proveedor, clave_idempotencia, huella_solicitud, creada_en, reserva_hasta)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP(6),
                       TIMESTAMPADD(SECOND,%s,UTC_TIMESTAMP(6)))""",
            (cuenta_id, agente_id, agente["nombre"], agente["version"], agente["precio_centavos"],
             agente["modelo"], modelo, proveedor, clave.encode("ascii"), huella, RESERVA_SEGUNDOS),
        )
        ejecucion = _leer(cuenta_id, ejecucion_id)
        confirmar()
        return ejecucion, True
    except Exception:
        revertir()
        raise


def cerrar_ejecucion(cuenta_id, ejecucion_id, *, resultado=None, resumen=None, motivo_fallo=None):
    try:
        consultar("SELECT id FROM cuentas WHERE id = %s FOR UPDATE", (cuenta_id,), uno=True)
        consultar(
            "SELECT id FROM ejecuciones_agentes WHERE id = %s AND cuenta_id = %s FOR UPDATE",
            (ejecucion_id, cuenta_id), uno=True,
        )
        _expirar(cuenta_id, ejecucion_id)
        if resultado is not None:
            actualizar(
                """UPDATE ejecuciones_agentes SET estado = 'exitosa', resultado = %s, resultado_resumen = %s,
                      cobro_centavos = precio_centavos, finalizada_en = UTC_TIMESTAMP(6)
                   WHERE id = %s AND cuenta_id = %s AND estado = 'pendiente'
                         AND reserva_hasta > UTC_TIMESTAMP(6)""",
                (resultado, resultado[:280] if resumen is None else resumen, ejecucion_id, cuenta_id),
            )
            _expirar(cuenta_id, ejecucion_id)
        else:
            actualizar(
                """UPDATE ejecuciones_agentes SET estado = 'fallida',
                      motivo_fallo = %s, finalizada_en = UTC_TIMESTAMP(6)
                   WHERE id = %s AND cuenta_id = %s AND estado = 'pendiente'""",
                (motivo_fallo, ejecucion_id, cuenta_id),
            )
        ejecucion = _leer(cuenta_id, ejecucion_id)
        confirmar()
        return ejecucion
    except Exception:
        revertir()
        raise


def ejecutar_invocacion(cuenta_id, agente_id, clave, datos, *, precio_confirmado=None):
    mensaje, huella = validar_invocacion(agente_id, clave, datos)
    fila, nueva = admitir(
        cuenta_id, agente_id, clave, huella, proveedor_ejecuciones.resolver_modelo,
        precio_confirmado=precio_confirmado,
    )
    if nueva:
        fila = ver_ejecucion(cuenta_id, fila["id"])
        if fila["estado"] == "pendiente":
            try:
                resultado = proveedor_ejecuciones.invocar(fila["proveedor"], fila["modelo_efectivo"], mensaje)
            except proveedor_ejecuciones.FalloProveedor as error:
                fila = cerrar_ejecucion(cuenta_id, fila["id"], motivo_fallo=str(error))
            else:
                resumen = resultado.replace(mensaje, "[entrada omitida]")[:280]
                fila = cerrar_ejecucion(cuenta_id, fila["id"], resultado=resultado, resumen=resumen)
    return fila


def ver_ejecucion(cuenta_id, ejecucion_id):
    try:
        _bloquear_cuenta_activa(cuenta_id)
        if not _leer(cuenta_id, ejecucion_id):
            confirmar()
            return None
        _expirar(cuenta_id, ejecucion_id)
        fila = _leer(cuenta_id, ejecucion_id)
        confirmar()
        return fila
    except Exception:
        revertir()
        raise


def listar(cuenta_id, antes_de, limite):
    try:
        _bloquear_cuenta_activa(cuenta_id)
        vencidas = consultar(
            """SELECT id FROM ejecuciones_agentes WHERE cuenta_id = %s AND estado = 'pendiente'
               AND reserva_hasta <= UTC_TIMESTAMP(6)""",
            (cuenta_id,),
        )
        for fila in vencidas:
            _expirar(cuenta_id, fila["id"])
        pagina, filtros = "", (cuenta_id,)
        if antes_de is not None:
            cursor = consultar(
                "SELECT creada_en FROM ejecuciones_agentes WHERE cuenta_id = %s AND id = %s",
                (cuenta_id, antes_de), uno=True,
            )
            if cursor is None:
                pagina, filtros = " AND id < %s", (cuenta_id, antes_de)
            else:
                pagina = " AND (creada_en < %s OR (creada_en = %s AND id < %s))"
                filtros = (cuenta_id, cursor["creada_en"], cursor["creada_en"], antes_de)
        filas = consultar(
            f"""SELECT id, agente_id, agente_nombre, agente_version, estado, creada_en,
                       finalizada_en, resultado_resumen, motivo_fallo, cobro_centavos
                FROM ejecuciones_agentes WHERE cuenta_id = %s{pagina}
                ORDER BY creada_en DESC, id DESC LIMIT %s""",
            (*filtros, limite),
        )
        saldo = _saldo(cuenta_id)
        confirmar()
        return filas, saldo
    except Exception:
        revertir()
        raise


def actividad(cuenta_id, agente_id, desde, hasta_exclusiva):
    propio = consultar(
        "SELECT id FROM agentes WHERE id = %s AND propietario_id = %s",
        (agente_id, cuenta_id), uno=True,
    )
    if propio is None:
        abort(404)
    return consultar(
        """SELECT DATE(creada_en) AS dia, COUNT(*) AS total,
                  COUNT(CASE WHEN estado = 'exitosa' THEN 1 END) AS exitosas,
                  COUNT(CASE WHEN estado = 'fallida' THEN 1 END) AS fallidas
           FROM ejecuciones_agentes
           WHERE agente_id = %s AND creada_en >= %s AND creada_en < %s
           GROUP BY DATE(creada_en) ORDER BY dia""",
        (agente_id, desde, hasta_exclusiva),
    )
