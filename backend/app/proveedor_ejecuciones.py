"""Inferencia de texto desde los destinos configurados por Marketplace."""
import json
from time import monotonic

import requests
from flask import abort, current_app

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_RESPUESTA = 64 * 1024
MAX_RESULTADO = 12000


class FalloProveedor(Exception):
    pass


def resolver_modelo(declarado):
    if current_app.config["EJECUCION_PROVEEDOR"] == "simulador":
        return "simulador", declarado
    modelo = current_app.config["OPENROUTER_MODELOS"].get(declarado)
    if not modelo or not current_app.config["OPENROUTER_API_KEY"]:
        abort(503, description="El modelo de ejecución no está configurado.")
    return "openrouter", modelo


def _resultado(datos):
    if not isinstance(datos, dict) or datos.get("error"):
        raise FalloProveedor("respuesta_invalida")
    try:
        opcion = datos["choices"][0]
        mensaje = opcion["message"]
        contenido = mensaje["content"]
        if (opcion.get("error") or opcion.get("finish_reason") == "error"
                or mensaje.get("role") != "assistant" or not isinstance(contenido, str)):
            raise FalloProveedor("respuesta_invalida")
        contenido.encode("utf-8")
    except (AttributeError, IndexError, KeyError, TypeError, UnicodeError):
        raise FalloProveedor("respuesta_invalida") from None
    if not contenido.strip() or len(contenido) > MAX_RESULTADO:
        raise FalloProveedor("respuesta_invalida")
    return contenido


def invocar(proveedor, modelo, mensaje):
    config = current_app.config
    if proveedor == "simulador":
        url = config["CASO"]["api_externa"]["url_simulador"] + "/chat/completions"
        clave = "simulada"
    else:
        url = OPENROUTER_URL
        clave = config["OPENROUTER_API_KEY"]
    limite = monotonic() + 12
    try:
        with requests.post(
            url, headers={"Authorization": f"Bearer {clave}", "Accept": "application/json"},
            json={"model": modelo, "messages": [{"role": "user", "content": mensaje}],
                  "stream": False, "max_tokens": 1024},
            timeout=(3, 7), allow_redirects=False, stream=True,
        ) as respuesta:
            if respuesta.status_code != 200:
                raise FalloProveedor("error_proveedor")
            cuerpo = bytearray()
            for fragmento in respuesta.iter_content(chunk_size=1024):
                if monotonic() >= limite:
                    raise FalloProveedor("tiempo_agotado")
                if len(cuerpo) + len(fragmento) > MAX_RESPUESTA:
                    raise FalloProveedor("respuesta_invalida")
                cuerpo.extend(fragmento)
            if monotonic() >= limite:
                raise FalloProveedor("tiempo_agotado")
            return _resultado(json.loads(cuerpo))
    except (ValueError, UnicodeError, RecursionError):
        raise FalloProveedor("respuesta_invalida") from None
    except requests.Timeout:
        raise FalloProveedor("tiempo_agotado") from None
    except requests.RequestException:
        raise FalloProveedor("error_proveedor") from None
