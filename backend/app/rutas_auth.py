"""Registro, inicio y cierre de sesión."""

from flask import Blueprint, abort, current_app, jsonify, request, session
from mysql.connector import Error as ErrorMySQL

from . import correo
from .contrasenas import ResultadoVerificacion, generar_hash, verificar_contrasena
from .db import actualizar, confirmar, consultar, ejecutar
from .seguridad import login_requerido, usuario_actual

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _datos() -> dict:
    return request.get_json(silent=True) or request.form.to_dict()


@bp.post("/registro")
def registro():
    datos = _datos()
    nombre = str(datos.get("nombre", "")).strip()
    email = str(datos.get("email", "")).strip().lower()
    password = str(datos.get("password", ""))
    rol = datos.get("rol", "")

    if not nombre or not email or "@" not in email:
        abort(400, description="Nombre y correo son obligatorios.")
    if len(password) < 6:
        abort(400, description="La contraseña debe tener al menos 6 caracteres.")

    if consultar("SELECT id FROM cuentas WHERE email = %s", (email,), uno=True):
        return jsonify(error="El correo ya está registrado."), 409

    roles = current_app.config["CASO"]["roles"]
    estado = "pendiente" if roles.get(rol, {}).get("requiere_aprobacion") else "activo"
    ejecutar(
        "INSERT INTO cuentas (nombre, email, password_hash, rol, estado) VALUES (%s, %s, %s, %s, %s)",
        (nombre, email, generar_hash(password), rol, estado),
    )
    confirmar()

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

    session.permanent = True
    session["id_cuenta"] = cuenta["id"]
    session["nombre"] = cuenta["nombre"]
    session["email"] = cuenta["email"]
    session["rol"] = cuenta["rol"]
    return jsonify(usuario=usuario_actual())


@bp.route("/salir", methods=["GET", "POST"])
def salir():
    session.clear()
    return jsonify(mensaje="Sesión cerrada.")


@bp.get("/yo")
@login_requerido
def yo():
    return jsonify(usuario=usuario_actual())
