"""Fábrica de la aplicación Flask."""
import logging

from flask import Flask, abort, jsonify, request
from werkzeug.exceptions import HTTPException

from . import (
    db, limite_login, rutas_aprobacion, rutas_auth, rutas_catalogo, rutas_ejecuciones,
    rutas_generales, rutas_internas, rutas_programaciones,
)
from .config import cargar_configuracion

ESCRITURAS_WEB = {
    "auth.registro",
    "auth.ingresar",
    "auth.salir",
    "general.actualizar_cuenta",
    "verificacion.aprobar",
    "verificacion.reenviar",
    "verificacion.mis_referidos",
    "catalogo.crear",
    "catalogo.editar",
    "catalogo.decision",
    "catalogo.probar",
    "ejecuciones.ejecutar_agente_web",
    "programaciones.crear_web",
    "programaciones.cambiar_estado_web",
}


def create_app() -> Flask:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    app = Flask(__name__)
    app.config.update(cargar_configuracion())
    limite_login.inicializar(app.config["LOGIN_LIMIT_DB"])

    app.register_blueprint(rutas_generales.bp)
    app.register_blueprint(rutas_auth.bp)
    app.register_blueprint(rutas_internas.bp)
    app.register_blueprint(rutas_aprobacion.bp)
    app.register_blueprint(rutas_catalogo.bp)
    app.register_blueprint(rutas_ejecuciones.bp)
    app.register_blueprint(rutas_programaciones.bp)
    app.teardown_appcontext(db.cerrar)

    @app.before_request
    def limitar_cuerpo():
        limite = app.config["MAX_CONTENT_LENGTH"]
        if request.content_length is not None and request.content_length > limite:
            abort(413, description="El cuerpo de la solicitud excede 32 KiB.")
        if request.content_length is None and request.environ.get("wsgi.input_terminated"):
            # Leer un byte extra permite distinguir un cuerpo exacto de uno truncado.
            request.max_content_length = limite + 1
            if len(request.get_data(cache=True)) > limite:
                abort(413, description="El cuerpo de la solicitud excede 32 KiB.")
            request.max_content_length = limite

    @app.before_request
    def proteger_escrituras_web():
        if request.endpoint not in ESCRITURAS_WEB or request.method not in {"POST", "PUT"}:
            return
        if request.headers.get("Origin") not in app.config["APP_ALLOWED_ORIGINS"]:
            abort(403, description="Origen de la solicitud no permitido.")
        if not request.is_json:
            abort(415, description="Envía el cuerpo de la solicitud en JSON.")

    @app.errorhandler(HTTPException)
    def error_http(error):
        respuesta = error.get_response()
        respuesta.set_data(app.json.dumps({"error": error.description or error.name}))
        respuesta.mimetype = "application/json"
        return respuesta

    @app.errorhandler(Exception)
    def error_inesperado(error):
        app.logger.exception("Error no controlado")
        return jsonify(error="Ocurrió un error interno."), 500

    return app
