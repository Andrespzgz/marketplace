"""Publicación y revisión administrativa de agentes."""
import requests
from flask import Blueprint, abort, current_app, jsonify, request

from .db import actualizar, confirmar, consultar, ejecutar, revertir
from .seguridad import rol_requerido, usuario_actual
from .validacion_agentes import validar_agente

bp = Blueprint("catalogo", __name__, url_prefix="/api")
_CAMPOS = "id, propietario_id, nombre, descripcion, precio_centavos, categoria, endpoint_prueba, modelo, estado, version, version_probada"


def _datos():
    try:
        return validar_agente(request.get_json(silent=True))
    except ValueError as error:
        abort(400, description=str(error))


def _version(datos):
    valor = datos.get("version") if isinstance(datos, dict) else None
    if type(valor) is not int or valor < 1:
        abort(400, description="Versión inválida.")
    return valor


@bp.get("/catalogo")
def catalogo():
    return jsonify(agentes=consultar("SELECT id, nombre, descripcion, precio_centavos, categoria, modelo FROM agentes WHERE estado = 'aprobado' ORDER BY id"))


@bp.get("/agentes/mios")
@rol_requerido("desarrollador")
def mios():
    return jsonify(agentes=consultar(f"SELECT {_CAMPOS} FROM agentes WHERE propietario_id = %s ORDER BY id", (usuario_actual()["id"],)))


@bp.post("/agentes")
@rol_requerido("desarrollador")
def crear():
    d = _datos()
    identificador = ejecutar("INSERT INTO agentes (propietario_id,nombre,descripcion,precio_centavos,categoria,endpoint_prueba,modelo) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                            (usuario_actual()["id"], d["nombre"], d["descripcion"], d["precio_centavos"], d["categoria"], d["endpoint_prueba"], d["modelo"]))
    confirmar()
    return jsonify(id=identificador, estado="pendiente"), 201


@bp.put("/agentes/<int:agente_id>")
@rol_requerido("desarrollador")
def editar(agente_id):
    datos = request.get_json(silent=True)
    version = _version(datos)
    d = _datos_con_version(datos)
    cuenta = usuario_actual()["id"]
    agente = consultar(f"SELECT {_CAMPOS} FROM agentes WHERE id = %s AND propietario_id = %s", (agente_id, cuenta), uno=True)
    if not agente:
        abort(404)
    if agente["version"] != version:
        abort(409, description="La versión cambió; actualiza la página.")
    if agente["estado"] == "pendiente":
        abort(409, description="El agente está en revisión.")
    campos = ("nombre", "descripcion", "precio_centavos", "categoria", "endpoint_prueba", "modelo")
    if agente["estado"] == "aprobado" and all(agente[c] == d[c] for c in campos):
        return jsonify(estado="aprobado", version=version)
    filas = actualizar("UPDATE agentes SET nombre=%s, descripcion=%s, precio_centavos=%s, categoria=%s, endpoint_prueba=%s, modelo=%s, estado='pendiente', version=version+1, version_probada=NULL WHERE id=%s AND propietario_id=%s AND version=%s AND estado IN ('aprobado','rechazado')",
                       tuple(d[c] for c in campos) + (agente_id, cuenta, version))
    if not filas:
        revertir()
        abort(409, description="La versión cambió; actualiza la página.")
    confirmar()
    return jsonify(estado="pendiente", version=version + 1)


def _datos_con_version(datos):
    if not isinstance(datos, dict):
        abort(400)
    try:
        return validar_agente({k: v for k, v in datos.items() if k != "version"})
    except ValueError as error:
        abort(400, description=str(error))


@bp.get("/agentes/pendientes")
@rol_requerido("admin")
def pendientes():
    return jsonify(agentes=consultar(f"SELECT {_CAMPOS} FROM agentes WHERE estado='pendiente' ORDER BY id"))


@bp.post("/agentes/<int:agente_id>/decision")
@rol_requerido("admin")
def decision(agente_id):
    datos = request.get_json(silent=True)
    version = _version(datos)
    if set(datos) != {"version", "decision"} or datos["decision"] not in ("aprobar", "rechazar"):
        abort(400)
    estado = "aprobado" if datos["decision"] == "aprobar" else "rechazado"
    condicion = " AND version_probada = version" if estado == "aprobado" else ""
    filas = actualizar("UPDATE agentes SET estado=%s, version=version+1, version_probada=NULL WHERE id=%s AND estado='pendiente' AND version=%s" + condicion, (estado, agente_id, version))
    if not filas:
        revertir()
        abort(409, description="Versión no vigente o falta una prueba exitosa.")
    confirmar()
    return jsonify(estado=estado)


@bp.post("/agentes/<int:agente_id>/probar")
@rol_requerido("admin")
def probar(agente_id):
    datos = request.get_json(silent=True)
    version = _version(datos)
    if set(datos) != {"version", "mensaje"} or not isinstance(datos["mensaje"], str) or not 1 <= len(datos["mensaje"].strip()) <= 4000:
        abort(400, description="Mensaje inválido.")
    agente = consultar("SELECT modelo FROM agentes WHERE id=%s AND estado='pendiente' AND version=%s", (agente_id, version), uno=True)
    if not agente:
        abort(409, description="Versión no vigente.")
    # Una nueva prueba invalida el éxito anterior antes de contactar al simulador.
    actualizar("UPDATE agentes SET version_probada=NULL WHERE id=%s AND estado='pendiente' AND version=%s", (agente_id, version))
    confirmar()
    base = current_app.config["EXTERNAL_API_BASE_URL"].rstrip("/")
    if base != "http://mock-api:9000/openrouter/api/v1":
        abort(503, description="El simulador no está configurado.")
    try:
        respuesta = requests.post(base + "/chat/completions", json={"model": agente["modelo"], "messages": [{"role": "user", "content": datos["mensaje"].strip()}]}, headers={"Authorization": "Bearer " + current_app.config["EXTERNAL_API_KEY"]}, timeout=10, allow_redirects=False)
        if respuesta.status_code != 200:
            raise ValueError("Respuesta no exitosa")
        texto = respuesta.json()["choices"][0]["message"]["content"]
        if not isinstance(texto, str) or not texto.strip():
            raise ValueError("Respuesta vacía")
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
        abort(502, description="La prueba del simulador falló.")
    filas = actualizar("UPDATE agentes SET version_probada=%s WHERE id=%s AND estado='pendiente' AND version=%s AND (version_probada IS NULL OR version_probada <> %s)", (version, agente_id, version, version))
    if not filas:
        vigente = consultar("SELECT version_probada FROM agentes WHERE id=%s AND estado='pendiente' AND version=%s", (agente_id, version), uno=True)
        if not vigente or vigente["version_probada"] != version:
            revertir()
            abort(409, description="La versión cambió durante la prueba.")
    confirmar()
    return jsonify(respuesta=texto, version=version)
