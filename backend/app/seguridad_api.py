"""Autenticación de la API de Marketplace con credenciales de cuenta."""
from functools import wraps
from hashlib import sha256

from flask import abort, g, request

from .db import consultar, revertir


def credencial_api_requerida(vista):
    @wraps(vista)
    def envoltura(*args, **kwargs):
        esquema, _, secreto = request.headers.get("Authorization", "").partition(" ")
        if (esquema.lower() != "bearer" or not secreto.startswith("mp_")
                or len(secreto) > 128 or not secreto.isascii() or any(c.isspace() for c in secreto)):
            abort(401, description="Credencial de Marketplace inválida.")

        cuenta = consultar(
            """SELECT c.id FROM credenciales_api k JOIN cuentas c ON c.id = k.cuenta_id
               WHERE k.verificador = %s AND c.estado = 'activo'""",
            (sha256(secreto.encode("ascii")).hexdigest(),), uno=True,
        )
        revertir()
        if cuenta is None:
            abort(401, description="Credencial de Marketplace inválida.")
        g.cuenta_api_id = cuenta["id"]
        return vista(*args, **kwargs)

    return envoltura
