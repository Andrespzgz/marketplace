"""API web privada para programar ejecuciones de agentes."""
from flask import Blueprint, abort, current_app, jsonify, request

from . import programaciones
from .seguridad import rol_requerido, usuario_actual

bp = Blueprint("programaciones", __name__, url_prefix="/api/web/programaciones")


@bp.before_request
def solo_marketplace():
    if current_app.config["CASO"]["clave"] != "marketplace":
        abort(404)


@bp.after_request
def impedir_cache(respuesta):
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@bp.get("")
@rol_requerido("desarrollador", "empresa")
def listar_web():
    return jsonify(programaciones=programaciones.listar(usuario_actual()["id"]))


@bp.post("")
@rol_requerido("desarrollador", "empresa")
def crear_web():
    identificador = programaciones.crear(usuario_actual()["id"], request.get_json(silent=True))
    return jsonify(id=str(identificador), estado="activa"), 201


@bp.post("/<int:programacion_id>/estado")
@rol_requerido("desarrollador", "empresa")
def cambiar_estado_web(programacion_id):
    if not 0 < programacion_id <= programaciones.MAX_ID:
        abort(404)
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict) or set(datos) != {"estado"}:
        abort(400, description="Indica un estado válido.")
    programaciones.cambiar_estado(usuario_actual()["id"], programacion_id, datos["estado"])
    return jsonify(id=str(programacion_id), estado=datos["estado"])
