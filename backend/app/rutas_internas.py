"""Endpoints internos para el robot C++ (servicio "worker").

Cada petición debe traer el encabezado X-Internal-Token con el valor de WORKER_TOKEN.
Agregue aquí los endpoints que necesiten sus robots.
"""
from hmac import compare_digest

from flask import Blueprint, Response, abort, current_app, jsonify, request

from . import correos_verificacion, ejecuciones, programaciones, verificacion
from .db import consultar

bp = Blueprint("interno", __name__, url_prefix="/api/internal")


@bp.before_request
def verificar_token():
    recibido = request.headers.get("X-Internal-Token", "").encode()
    esperado = current_app.config["WORKER_TOKEN"].encode()
    if not compare_digest(recibido, esperado):
        abort(401)


@bp.get("/pendientes")
def pendientes():
    """Cuentas pendientes de aprobación, una por línea: id|nombre|email."""
    cuentas = consultar("SELECT id, nombre, email FROM cuentas WHERE estado = 'pendiente' ORDER BY id")
    lineas = [f"{c['id']}|{c['nombre']}|{c['email']}" for c in cuentas]
    return Response("\n".join(lineas) + ("\n" if lineas else ""), mimetype="text/plain")


@bp.get("/aprobaciones/candidatos")
def candidatos():
    verificacion.exigir_habilitada()
    cuentas = consultar(
        "SELECT id, nombre, email, rol FROM cuentas WHERE estado = 'pendiente' ORDER BY id"
    )
    lineas = []
    for cuenta in cuentas:
        longitud, correo_valido, rol_valido = verificacion.criterios_perfil(cuenta)
        lineas.append(f"{cuenta['id']} {longitud} {int(correo_valido)} {int(rol_valido)}\n")
    return Response("".join(lineas), mimetype="text/plain")


@bp.post("/aprobaciones/<int:cuenta_id>")
def aprobar_por_robot(cuenta_id):
    return jsonify(resultado=verificacion.aprobar(cuenta_id))


@bp.post("/aprobaciones/correos")
def procesar_correos():
    verificacion.exigir_habilitada()
    return jsonify(resultado=correos_verificacion.procesar_uno())


@bp.post("/ejecuciones/recuperar")
def recuperar_ejecuciones():
    if current_app.config["CASO"]["clave"] != "marketplace":
        abort(404)
    return jsonify(recuperadas=ejecuciones.recuperar_vencidas())


@bp.post("/programaciones/despachar")
def despachar_programaciones():
    if current_app.config["CASO"]["clave"] != "marketplace":
        return jsonify(resultado="no_aplica")
    return jsonify(programaciones.despachar_siguiente())
