"""Carga de configuración desde variables de entorno."""
import json
import os
from datetime import timedelta
from pathlib import Path
from tempfile import gettempdir
from urllib.parse import urlsplit

from cryptography.fernet import Fernet

RAIZ_CASOS = Path(__file__).resolve().parents[2] / "casos"
ORIGENES_LOCALES = (
    "http://localhost:8080",
    "http://127.0.0.1:8080",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def cargar_caso() -> dict:
    """Lee casos/<caso>/caso.json: roles, cuentas de prueba y API externa."""
    caso = os.environ.get("CASO", "healthsync").lower()
    with open(RAIZ_CASOS / caso / "caso.json", encoding="utf-8") as archivo:
        datos = json.load(archivo)
    datos["clave"] = caso
    return datos


def parametros_db() -> dict:
    return {
        "host": os.environ.get("DB_HOST", "db"),
        "port": int(os.environ.get("DB_PORT", "3306")),
        "user": os.environ.get("DB_USER", "root"),
        "password": os.environ.get("MYSQL_ROOT_PASSWORD", "root"),
        "database": os.environ.get("MYSQL_DATABASE", "app"),
        "connection_timeout": 5,
    }


def cargar_configuracion() -> dict:
    secreto = os.environ.get("SECRET_KEY", "").strip()
    if len(secreto) < 32:
        raise RuntimeError("Configura SECRET_KEY con un valor aleatorio de al menos 32 caracteres.")

    origenes = frozenset(
        origen.strip().rstrip("/")
        for origen in os.environ.get("APP_ALLOWED_ORIGINS", ",".join(ORIGENES_LOCALES)).split(",")
        if origen.strip()
    )
    if not origenes:
        raise RuntimeError("APP_ALLOWED_ORIGINS debe incluir al menos un origen web.")
    for origen in origenes:
        url = urlsplit(origen)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username is not None
            or url.path or url.query or url.fragment
            or (url.scheme == "http" and url.hostname not in {"localhost", "127.0.0.1", "::1"})
        ):
            raise RuntimeError("APP_ALLOWED_ORIGINS solo admite orígenes HTTPS o HTTP locales.")

    caso = cargar_caso()
    clave_verificacion = os.environ.get("MARKETPLACE_VERIFICATION_KEY", "").strip()
    cifrador = None
    token_worker = os.environ.get("WORKER_TOKEN", "worker-token")
    if caso["clave"] == "marketplace" and clave_verificacion:
        try:
            cifrador = Fernet(clave_verificacion)
        except ValueError:
            raise RuntimeError("MARKETPLACE_VERIFICATION_KEY debe ser una clave Fernet válida.") from None
        if len(token_worker) < 32:
            raise RuntimeError("Configura un WORKER_TOKEN aleatorio de al menos 32 caracteres.")
    url_externa = os.environ.get("EXTERNAL_API_BASE_URL", "").strip() or caso["api_externa"]["url_simulador"]
    proveedor_ejecucion = os.environ.get("MARKETPLACE_EJECUCION_PROVEEDOR", "simulador").strip()
    if proveedor_ejecucion not in {"simulador", "openrouter"}:
        raise RuntimeError("MARKETPLACE_EJECUCION_PROVEEDOR debe ser simulador u openrouter.")
    try:
        mapa_modelos = json.loads(os.environ.get("MARKETPLACE_OPENROUTER_MODELOS", "{}"))
    except (ValueError, RecursionError):
        raise RuntimeError("MARKETPLACE_OPENROUTER_MODELOS debe ser un objeto JSON.") from None
    if not isinstance(mapa_modelos, dict) or any(
        not isinstance(modelo, str) or not 1 <= len(modelo) <= 255
        or not modelo.isascii() or any(c.isspace() for c in modelo)
        or modelo.count("/") != 1 or not all(modelo.split("/"))
        for modelo in mapa_modelos.values()
    ):
        raise RuntimeError("Configura correspondencias de modelos OpenRouter con el formato proveedor/modelo.")
    return {
        "SECRET_KEY": secreto,
        "APP_ALLOWED_ORIGINS": origenes,
        "SESSION_COOKIE_NAME": "sesion",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": any(origen.startswith("https://") for origen in origenes),
        "SESSION_REFRESH_EACH_REQUEST": False,
        "PERMANENT_SESSION_LIFETIME": timedelta(hours=8),
        "MAX_CONTENT_LENGTH": 32 * 1024,
        "LOGIN_LIMIT_DB": os.environ.get(
            "LOGIN_LIMIT_DB", str(Path(gettempdir()) / "marketplace-login.sqlite3")
        ),
        "LOGIN_ATTEMPT_LIMIT": 10,
        "LOGIN_ATTEMPT_WINDOW": 60,
        "LOGIN_TRUSTED_PROXY": os.environ.get("LOGIN_TRUSTED_PROXY", ""),
        "CASO": caso,
        "DB": parametros_db(),
        "WORKER_TOKEN": token_worker,
        "VERIFICACION_CIFRADOR": cifrador,
        "SMTP_HOST": os.environ.get("SMTP_HOST", "mailpit"),
        "SMTP_PORT": int(os.environ.get("SMTP_PORT", "1025")),
        "MAIL_FROM": os.environ.get("MAIL_FROM", f"no-responder@{caso['clave']}.test"),
        "EXTERNAL_API_BASE_URL": url_externa.rstrip("/"),
        "EXTERNAL_API_KEY": os.environ.get("EXTERNAL_API_KEY", ""),
        "EJECUCION_PROVEEDOR": proveedor_ejecucion,
        "OPENROUTER_API_KEY": os.environ.get("MARKETPLACE_OPENROUTER_API_KEY", "").strip(),
        "OPENROUTER_MODELOS": mapa_modelos,
    }
