"""Rutas de soporte y ejemplos: salud, configuración, directorio, perfil y API externa."""
from flask import Blueprint, abort, current_app, jsonify, request

from . import api_externa, verificacion
from .db import actualizar, confirmar, consultar
from .seguridad import consultar_cuenta_activa, login_requerido, usuario_actual

bp = Blueprint("general", __name__, url_prefix="/api")


@bp.get("/salud")
def salud():
    consultar("SELECT 1 AS ok", uno=True)
    return jsonify(estado="ok")


@bp.get("/config")
def config_publica():
    caso = current_app.config["CASO"]
    return jsonify(
        caso=caso["clave"],
        nombre=caso["nombre"],
        roles=caso["roles"],
        api_externa=current_app.config["EXTERNAL_API_BASE_URL"],
        verificacion=verificacion.habilitada(),
    )


# ----------------------------------------------------------------- Directorio
@bp.get("/directorio")
def directorio():
    """Busca cuentas activas por nombre. Ejemplo para el directorio o catálogo del caso."""
    termino = request.args.get("q", "")
    resultados = consultar(
        "SELECT id, nombre, rol FROM cuentas "
        "WHERE estado = 'activo' AND nombre LIKE %s ORDER BY nombre",
        (f"%{termino}%",),
    )
    return jsonify(resultados=resultados)


# --------------------------------------------------------------------- Perfil
def _perfil_propio(id_cuenta):
    cuenta = usuario_actual()
    if cuenta["id"] != id_cuenta:
        abort(403)
    return cuenta


@bp.get("/cuentas/<int:id_cuenta>")
@login_requerido
def ver_cuenta(id_cuenta):
    return jsonify(cuenta=_perfil_propio(id_cuenta))


@bp.put("/cuentas/<int:id_cuenta>")
@login_requerido
def actualizar_cuenta(id_cuenta):
    cuenta = _perfil_propio(id_cuenta)
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict) or datos.keys() != {"nombre"} or not isinstance(datos["nombre"], str):
        abort(400, description="Solo se admite el campo nombre como texto.")

    nombre = datos["nombre"].strip()
    if not 1 <= len(nombre) <= 120:
        abort(400, description="El nombre debe tener entre 1 y 120 caracteres.")
    try:
        nombre.encode("utf-8")
    except UnicodeEncodeError:
        abort(400, description="El nombre debe ser texto Unicode válido.")

    if nombre == cuenta["nombre"]:
        return jsonify(cuenta=cuenta)

    filas = actualizar(
        "UPDATE cuentas SET nombre = %s WHERE id = %s AND estado = 'activo'",
        (nombre, id_cuenta),
    )
    confirmar()
    if filas:
        return jsonify(cuenta={**cuenta, "nombre": nombre})

    # Otra solicitud pudo guardar el mismo nombre o desactivar la cuenta.
    cuenta = consultar_cuenta_activa(id_cuenta)
    if cuenta is None:
        abort(401)
    return jsonify(cuenta=cuenta)


# ---------------------------------------------------------------- API externa
@bp.get("/ejemplo/api-externa")
@login_requerido
def ejemplo_api_externa():
    """Consulta la API externa del caso. Opcionalmente recibe la URL a consultar."""
    caso = current_app.config["CASO"]["clave"]
    direccion = request.args.get("url")
    try:
        if direccion:
            respuesta = api_externa.get(direccion)
            return jsonify(estado=respuesta.status_code, contenido=respuesta.text)
        if caso == "healthsync":
            respuesta = api_externa.get(
                api_externa.url("dataPoints"),
                params={"schema": "heart-rate", "usuario": usuario_actual()["id"], "dias": 1},
            )
            return jsonify(fuente="Open mHealth (simulada)", muestras=respuesta.json()[:5])
        respuesta = api_externa.post(
            api_externa.url("chat/completions"),
            {"model": "simulado/eco-1", "messages": [{"role": "user", "content": "Hola desde la plantilla"}]},
        )
        return jsonify(fuente="OpenRouter (simulada)", respuesta=respuesta.json()["choices"][0]["message"]["content"])
    except api_externa.ErrorApiExterna as error:
        return jsonify(error=f"La API externa no respondió: {error}"), 502
