"""Canal administrativo y consulta de referidos propios."""

from flask import Blueprint, jsonify

from . import correos_verificacion, verificacion
from .db import consultar
from .seguridad import login_requerido, rol_requerido, usuario_actual

bp = Blueprint("verificacion", __name__, url_prefix="/api")


@bp.get("/aprobaciones")
@rol_requerido("admin")
def solicitudes():
    verificacion.exigir_habilitada()
    pendientes = consultar(
        "SELECT id, nombre, email, rol FROM cuentas WHERE estado = 'pendiente' ORDER BY id"
    )
    agotados = consultar(
        """SELECT c.id, c.nombre, c.email FROM correos_bienvenida b
           JOIN cuentas c ON c.id = b.cuenta_id WHERE b.estado = 'agotado' ORDER BY c.id"""
    )
    return jsonify(pendientes=pendientes, correos_agotados=agotados)


@bp.post("/aprobaciones/<int:cuenta_id>")
@rol_requerido("admin")
def aprobar(cuenta_id):
    resultado = verificacion.aprobar(cuenta_id, administrador_id=usuario_actual()["id"])
    return jsonify(resultado=resultado)


@bp.post("/aprobaciones/<int:cuenta_id>/reenviar")
@rol_requerido("admin")
def reenviar(cuenta_id):
    verificacion.exigir_habilitada()
    correos_verificacion.reintentar_agotado(cuenta_id)
    return jsonify(resultado="programado"), 202


@bp.post("/referidos/yo")
@login_requerido
def mis_referidos():
    verificacion.exigir_habilitada()
    return jsonify(verificacion.resumen_referidos(usuario_actual()["id"]))
