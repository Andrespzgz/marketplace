"""Registro, inicio y cierre de sesión."""

from flask import Blueprint, abort, current_app, jsonify, request, session
from mysql.connector import Error as ErrorMySQL
from mysql.connector import IntegrityError, errorcode
from werkzeug.exceptions import TooManyRequests

from . import correo, limite_login, verificacion
from .contrasenas import ResultadoVerificacion, generar_hash, verificar_contrasena
from .db import actualizar, confirmar, consultar, ejecutar, revertir
from .seguridad import login_requerido, perfil_publico, usuario_actual
from .validacion_cuentas import correo_valido

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

def _datos() -> dict:
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        abort(400, description="Se esperaba un objeto JSON.")
    return datos


@bp.after_request
def evitar_cache(respuesta):
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@bp.post("/registro")
def registro():
    datos = _datos()
    campos = ("nombre", "email", "password", "rol")
    if any(not isinstance(datos.get(campo), str) for campo in campos):
        abort(400, description="Nombre, correo, contraseña y rol deben enviarse como texto.")

    nombre = datos["nombre"].strip()
    email = datos["email"].strip().lower()
    password = datos["password"]
    rol = datos["rol"]
    caso = current_app.config["CASO"]
    configuracion_rol = caso["roles"].get(rol, {})
    if not configuracion_rol.get("registro_publico"):
        abort(400, description="El rol no está disponible para el registro público.")
    if not 1 <= len(nombre) <= 120:
        abort(400, description="El nombre debe tener entre 1 y 120 caracteres.")
    if not correo_valido(email):
        abort(400, description="El correo no tiene un formato válido.")
    if not 6 <= len(password) <= 256:
        abort(400, description="La contraseña debe tener entre 6 y 256 caracteres.")
    try:
        nombre.encode("utf-8")
        password.encode("utf-8")
    except UnicodeEncodeError:
        abort(400, description="El nombre y la contraseña deben ser texto Unicode válido.")

    if consultar("SELECT id FROM cuentas WHERE email = %s", (email,), uno=True):
        return jsonify(error="El correo ya está registrado."), 409

    requiere_aprobacion = caso["clave"] == "marketplace" or configuracion_rol.get("requiere_aprobacion")
    estado = "pendiente" if requiere_aprobacion else "activo"
    password_hash = generar_hash(password)
    try:
        codigo = datos.get("codigo_referido", "")
        referidor = verificacion.buscar_referidor(codigo) if codigo != "" else None
        nueva_id = ejecutar(
            "INSERT INTO cuentas (nombre, email, password_hash, rol, estado) VALUES (%s, %s, %s, %s, %s)",
            (nombre, email, password_hash, rol, estado),
        )
        if referidor is not None:
            ejecutar(
                "INSERT INTO vinculaciones_referido (cuenta_id, referidor_id) VALUES (%s, %s)",
                (nueva_id, referidor),
            )
        confirmar()
    except IntegrityError as error:
        revertir()
        if error.errno != errorcode.ER_DUP_ENTRY:
            raise
        return jsonify(error="El correo ya está registrado."), 409

    texto = (
        "Su cuenta fue creada y quedó pendiente de aprobación."
        if estado == "pendiente"
        else "Su cuenta fue creada y ya puede iniciar sesión."
    )
    correo.enviar(email, "Registro recibido", f"Hola {nombre}. {texto}")
    return jsonify(mensaje=texto), 201


def _migrar_hash(cuenta: dict, password: str) -> bool:
    hash_nuevo = generar_hash(password)
    try:
        filas = actualizar(
            """UPDATE cuentas SET password_hash = %s
               WHERE id = %s AND estado = 'activo' AND CAST(password_hash AS BINARY) = %s""",
            (hash_nuevo, cuenta["id"], cuenta["password_hash"].encode("ascii")),
        )
        confirmar()
        return filas == 1
    except ErrorMySQL:
        current_app.logger.exception("No se pudo actualizar el hash de la cuenta.")
        abort(503, description="No se pudo completar el inicio de sesión.")


@bp.post("/ingresar")
def ingresar():
    config = current_app.config
    ip = limite_login.ip_cliente(
        request.remote_addr, request.headers.get("X-Real-IP"), config["LOGIN_TRUSTED_PROXY"]
    )
    espera = limite_login.registrar_intento(
        config["LOGIN_LIMIT_DB"], ip, config["LOGIN_ATTEMPT_LIMIT"], config["LOGIN_ATTEMPT_WINDOW"]
    )
    if espera:
        raise TooManyRequests(
            description="Demasiados intentos de inicio de sesión. Intenta más tarde.",
            retry_after=espera,
        )

    datos = _datos()
    email = str(datos.get("email", "")).strip().lower()
    password = str(datos.get("password", ""))

    cuenta = consultar(
        "SELECT id, nombre, email, rol, estado, password_hash FROM cuentas WHERE email = %s",
        (email,),
        uno=True,
    )
    if not cuenta:
        return jsonify(error="Correo o contraseña incorrectos."), 401
    resultado = verificar_contrasena(password, cuenta["password_hash"])
    if resultado is ResultadoVerificacion.INVALIDA:
        return jsonify(error="Correo o contraseña incorrectos."), 401
    if cuenta["estado"] != "activo":
        return jsonify(error=f"La cuenta está en estado '{cuenta['estado']}'."), 403

    if resultado is ResultadoVerificacion.VALIDA_LEGADA and not _migrar_hash(cuenta, password):
        # Al cerrar la transacción anterior, la consulta ve la fila vigente.
        cuenta = consultar(
            "SELECT id, nombre, email, rol, estado, password_hash FROM cuentas WHERE id = %s",
            (cuenta["id"],),
            uno=True,
        )
        if not cuenta:
            return jsonify(error="Correo o contraseña incorrectos."), 401
        vigente = verificar_contrasena(password, cuenta["password_hash"])
        if vigente is ResultadoVerificacion.INVALIDA:
            return jsonify(error="Correo o contraseña incorrectos."), 401
        if cuenta["estado"] != "activo":
            return jsonify(error=f"La cuenta está en estado '{cuenta['estado']}'."), 403
        if vigente is ResultadoVerificacion.VALIDA_LEGADA:
            abort(503, description="No se pudo completar el inicio de sesión.")

    session.clear()
    session.permanent = True
    session["id_cuenta"] = cuenta["id"]
    return jsonify(usuario=perfil_publico(cuenta))


@bp.post("/salir")
def salir():
    session.clear()
    return jsonify(mensaje="Sesión cerrada.")


@bp.get("/yo")
@login_requerido
def yo():
    return jsonify(usuario=usuario_actual())
