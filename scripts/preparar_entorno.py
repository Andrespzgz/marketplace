#!/usr/bin/env python3
"""Genera el .env local para una instalación nueva."""

import argparse
import base64
import secrets
from pathlib import Path


RAIZ = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--caso", choices=("marketplace", "healthsync"), default="marketplace")
    args = parser.parse_args()

    valores = {
        "CASO": args.caso,
        "SECRET_KEY": secrets.token_urlsafe(32),
        "WORKER_TOKEN": secrets.token_urlsafe(32),
        "MARKETPLACE_VERIFICATION_KEY": (
            base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
            if args.caso == "marketplace"
            else ""
        ),
    }

    try:
        plantilla = (RAIZ / ".env.example").read_text(encoding="utf-8")
        lineas = []
        for linea in plantilla.splitlines():
            clave, separador, _ = linea.partition("=")
            if separador and clave in valores:
                linea = f"{clave}={valores.pop(clave)}"
            lineas.append(linea)
        if valores:
            parser.exit(1, f"Faltan variables en .env.example: {', '.join(valores)}.\n")
        with (RAIZ / ".env").open("x", encoding="utf-8", newline="\n") as archivo:
            archivo.write("\n".join(lineas) + "\n")
    except FileExistsError:
        parser.exit(1, "Ya existe .env. Se conservaron sus valores.\n")
    except OSError as error:
        parser.exit(1, f"No se pudo preparar .env: {error}\n")

    print(f"Se creó .env para {args.caso}. Ya puede ejecutar docker compose up --build.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
