"""Límite de intentos compartido por los procesos del backend."""

import socket
import sqlite3
from contextlib import closing
from ipaddress import ip_address
from math import ceil
from time import time


def inicializar(ruta: str) -> None:
    with closing(sqlite3.connect(ruta)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS intentos (ip TEXT NOT NULL, momento REAL NOT NULL)")
        db.execute("CREATE INDEX IF NOT EXISTS ix_intentos_ip_momento ON intentos (ip, momento)")
        db.execute("CREATE INDEX IF NOT EXISTS ix_intentos_momento ON intentos (momento)")


def ip_cliente(remota: str | None, reenviada: str | None, proxy: str) -> str:
    remota = remota or "desconocida"
    if not proxy or not reenviada:
        return remota
    try:
        direcciones = {
            info[4][0] for info in socket.getaddrinfo(proxy, None, type=socket.SOCK_STREAM)
        }
        if remota in direcciones:
            return str(ip_address(reenviada))
    except (OSError, ValueError):
        pass
    return remota


def registrar_intento(ruta: str, ip: str, limite: int, segundos: int) -> int:
    """Consume un intento o devuelve los segundos que el cliente debe esperar."""
    with closing(sqlite3.connect(ruta)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        ahora = time()
        db.execute("DELETE FROM intentos WHERE momento <= ?", (ahora - segundos,))
        cantidad, primero = db.execute(
            "SELECT COUNT(*), MIN(momento) FROM intentos WHERE ip = ?", (ip,)
        ).fetchone()
        if cantidad >= limite:
            return max(1, ceil(primero + segundos - ahora))
        db.execute("INSERT INTO intentos (ip, momento) VALUES (?, ?)", (ip, ahora))
        return 0
