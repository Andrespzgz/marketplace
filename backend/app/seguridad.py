"""Utilidades de autenticación y autorización."""
from functools import wraps

from flask import abort, g, session

from .db import consultar


def perfil_publico(cuenta):
    return {campo: cuenta[campo] for campo in ("id", "nombre", "email", "rol")}


def consultar_cuenta_activa(id_cuenta):
    return consultar(
        "SELECT id, nombre, email, rol FROM cuentas WHERE id = %s AND estado = %s",
        (id_cuenta, "activo"),
        uno=True,
    )


def usuario_actual():
    if "usuario_actual" not in g:
        id_cuenta = session.get("id_cuenta")
        g.usuario_actual = (
            consultar_cuenta_activa(id_cuenta)
            if type(id_cuenta) is int and id_cuenta > 0
            else None
        )
    return g.usuario_actual


def login_requerido(vista):
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if usuario_actual() is None:
            abort(401)
        return vista(*args, **kwargs)

    return envoltura


def rol_requerido(*roles):
    """Uso: @rol_requerido("admin") debajo de la definición de la ruta."""

    def decorador(vista):
        @wraps(vista)
        def envoltura(*args, **kwargs):
            usuario = usuario_actual()
            if usuario is None:
                abort(401)
            if usuario["rol"] not in roles:
                abort(403)
            return vista(*args, **kwargs)

        return envoltura

    return decorador
