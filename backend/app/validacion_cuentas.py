"""Validación de los datos de contacto compartida por el alta y la revisión."""
import re

_ATOMO_EMAIL = r"[a-z0-9!#$%&'*+/=?^_{}\x60|~-]+"
_LOCAL_EMAIL = re.compile(rf"{_ATOMO_EMAIL}(?:\.{_ATOMO_EMAIL})*")
_ETIQUETA_DOMINIO = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_DOMINIO_EMAIL = re.compile(rf"{_ETIQUETA_DOMINIO}(?:\.{_ETIQUETA_DOMINIO})+")


def correo_valido(email: str) -> bool:
    local, separador, dominio = email.partition("@")
    return (
        len(email) <= 254
        and len(local) <= 64
        and bool(separador and _LOCAL_EMAIL.fullmatch(local) and _DOMINIO_EMAIL.fullmatch(dominio))
    )
