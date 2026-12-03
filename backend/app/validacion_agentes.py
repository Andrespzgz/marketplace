"""Validación de publicaciones del catálogo, sin acceder a URLs externas."""
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

MODELOS = ("simulado/eco-1", "simulado/resumen-1", "simulado/lento-1")
_PRECIO = re.compile(r"(?:0|[1-9][0-9]*)(?:\.[0-9]{1,2})?\Z")


def validar_agente(datos):
    if not isinstance(datos, dict) or set(datos) != {
        "nombre", "descripcion", "precio", "categoria", "endpoint_prueba", "modelo"
    }:
        raise ValueError("Se requieren todos los campos del agente.")
    resultado = {}
    for campo, limite in (("nombre", 120), ("descripcion", 4000), ("categoria", 80), ("endpoint_prueba", 2048)):
        valor = datos[campo]
        if not isinstance(valor, str) or not valor.strip() or len(valor.strip()) > limite:
            raise ValueError(f"{campo} inválido.")
        valor = valor.strip()
        try:
            valor.encode("utf-8")
        except UnicodeEncodeError as error:
            raise ValueError(f"{campo} inválido.") from error
        resultado[campo] = valor
    precio = datos["precio"]
    if isinstance(precio, bool) or not isinstance(precio, (str, int, float)):
        raise ValueError("Precio inválido.")
    texto = str(precio)
    if not _PRECIO.fullmatch(texto) or len(texto) > 18:
        raise ValueError("El precio debe ser no negativo y tener hasta dos decimales.")
    try:
        centavos = int(Decimal(texto) * 100)
    except (InvalidOperation, ValueError) as error:
        raise ValueError("Precio inválido.") from error
    if centavos > 18446744073709551615:
        raise ValueError("Precio demasiado alto.")
    resultado["precio_centavos"] = centavos
    if datos["modelo"] not in MODELOS:
        raise ValueError("Modelo no admitido.")
    resultado["modelo"] = datos["modelo"]
    url = resultado["endpoint_prueba"]
    try:
        partes = urlsplit(url)
        puerto = partes.port
        if (partes.scheme not in ("http", "https") or not partes.hostname or partes.username is not None
                or partes.password is not None or any(c.isspace() or ord(c) < 32 for c in url)
                or (puerto is not None and puerto == 0)):
            raise ValueError
    except ValueError as error:
        raise ValueError("Endpoint de prueba inválido.") from error
    return resultado
