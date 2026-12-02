"""Generación y verificación de hashes de contraseñas."""

import hashlib
import hmac
import re
from enum import Enum, auto

from werkzeug.security import check_password_hash, generate_password_hash


_METODO = "scrypt:131072:8:1"
_LONGITUD_SAL = 16
_FORMATO_SCRYPT = re.compile(
    rf"{re.escape(_METODO)}\$[A-Za-z0-9]{{{_LONGITUD_SAL}}}\$[0-9a-f]{{128}}"
)
_FORMATO_MD5 = re.compile(r"[0-9a-f]{32}")


class ResultadoVerificacion(Enum):
    INVALIDA = auto()
    VALIDA = auto()
    VALIDA_LEGADA = auto()


def generar_hash(contrasena: str) -> str:
    """Genera un hash scrypt con una sal aleatoria individual."""
    return generate_password_hash(
        contrasena, method=_METODO, salt_length=_LONGITUD_SAL
    )


def verificar_contrasena(
    contrasena: str, hash_almacenado: str
) -> ResultadoVerificacion:
    """Verifica el formato vigente o reconoce una coincidencia MD5 legada."""
    if _FORMATO_SCRYPT.fullmatch(hash_almacenado):
        if check_password_hash(hash_almacenado, contrasena):
            return ResultadoVerificacion.VALIDA
    elif _FORMATO_MD5.fullmatch(hash_almacenado):
        digest = hashlib.md5(contrasena.encode("utf-8")).hexdigest()
        if hmac.compare_digest(digest, hash_almacenado):
            return ResultadoVerificacion.VALIDA_LEGADA

    return ResultadoVerificacion.INVALIDA
