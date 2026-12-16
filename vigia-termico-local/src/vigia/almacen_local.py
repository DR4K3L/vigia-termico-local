"""Datos locales en SQLite (sustituyen a Google Sheets vía Zapier MCP) · Vigía Térmico local U5.

data/vigia_local.sqlite tiene dos tablas:
  - lecturas_oro: la misma muestra sintética de la U4 (data/lecturas_oro_muestra.csv:
    circuito, hora, temp_prom_C, temp_max_C, alarmas). Se carga sola la primera vez.
  - ordenes: pendiente_aprobacion → en_cola → enviada  (o rechazada).
"""
from __future__ import annotations

import csv
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import config

CSV_LECTURAS = config.RAIZ / "data" / "lecturas_oro_muestra.csv"

ESQUEMA_ORDENES = """
CREATE TABLE IF NOT EXISTS ordenes (
  id_orden     TEXT PRIMARY KEY,
  circuito     TEXT NOT NULL,
  prioridad    TEXT NOT NULL,
  resumen      TEXT NOT NULL,
  estado       TEXT NOT NULL,
  destinatario TEXT,
  creada       TEXT NOT NULL,
  actualizada  TEXT NOT NULL
)"""


def _ahora() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def conectar(ruta: Path | None = None) -> sqlite3.Connection:
    ruta = Path(ruta or config.DB_LOCAL)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta)
    con.row_factory = sqlite3.Row
    con.execute(ESQUEMA_ORDENES)
    return con


# ------------------------------- lecturas -----------------------------------
def cargar_lecturas(con: sqlite3.Connection, ruta_csv: Path = CSV_LECTURAS) -> int:
    with Path(ruta_csv).open(encoding="utf-8-sig", newline="") as f:
        filas = list(csv.DictReader(f))
    con.execute("DROP TABLE IF EXISTS lecturas_oro")
    con.execute("CREATE TABLE lecturas_oro (circuito TEXT, hora TEXT, temp_prom_C REAL, "
                "temp_max_C REAL, alarmas INTEGER)")
    con.executemany("INSERT INTO lecturas_oro VALUES (?,?,?,?,?)",
                    [(r["circuito"], r["hora"], float(r["temp_prom_C"]), float(r["temp_max_C"]),
                      int(r["alarmas"])) for r in filas])
    con.execute("CREATE INDEX IF NOT EXISTS idx_lecturas ON lecturas_oro (circuito, hora)")
    con.commit()
    return len(filas)


def _asegurar_lecturas(con: sqlite3.Connection) -> None:
    existe = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='lecturas_oro'").fetchone()
    if not existe:
        cargar_lecturas(con)


def resumen_lecturas(circuito: str, desde: str, hasta: str, con: sqlite3.Connection | None = None) -> str:
    """Resumen corto y citable de UN circuito en un rango (la «V2» de leer_lecturas de la U4)."""
    con = con or conectar()
    _asegurar_lecturas(con)
    rango = (circuito, desde, hasta)
    f = con.execute("SELECT COUNT(*) n, MIN(hora) h0, MAX(hora) h1, AVG(temp_prom_C) prom, "
                    "MAX(temp_max_C) maxi, SUM(alarmas) alarmas FROM lecturas_oro "
                    "WHERE circuito = ? AND hora >= ? AND hora <= ?", rango).fetchone()
    if not f or not f["n"]:
        return "No tengo ese dato en las fuentes cargadas."
    hora_max = con.execute("SELECT hora FROM lecturas_oro WHERE circuito = ? AND hora >= ? AND hora <= ? "
                           "ORDER BY temp_max_C DESC LIMIT 1", rango).fetchone()["hora"]
    horas_alarma = [r["hora"][5:16] for r in con.execute(
        "SELECT hora FROM lecturas_oro WHERE circuito = ? AND hora >= ? AND hora <= ? AND alarmas > 0 "
        "ORDER BY hora LIMIT 5", rango)]
    texto = (f"Fuente: hoja lecturas_oro (SQLite local) · {circuito} · {f['h0']} a {f['h1']} · "
             f"{f['n']} horas · promedio {f['prom']:.2f} °C · máximo {f['maxi']:.2f} °C a las {hora_max} · "
             f"{int(f['alarmas'] or 0)} lecturas en alarma (> 70 °C)")
    if horas_alarma:
        texto += f" · horas con alarma: {', '.join(horas_alarma)}"
    return texto + "."


# -------------------------------- órdenes -----------------------------------
def guardar_borrador(id_orden: str, circuito: str, prioridad: str, resumen: str,
                     con: sqlite3.Connection | None = None) -> str:
    con = con or conectar()
    fila = con.execute("SELECT estado FROM ordenes WHERE id_orden = ?", (id_orden,)).fetchone()
    if fila:
        return f"BORRADOR_YA_EXISTE id_orden={id_orden} estado={fila['estado']}"
    con.execute("INSERT INTO ordenes VALUES (?,?,?,?,?,?,?,?)",
                (id_orden, circuito, prioridad, resumen, "pendiente_aprobacion", None, _ahora(), _ahora()))
    con.commit()
    return f"BORRADOR_GUARDADO id_orden={id_orden}"


def estado_orden(id_orden: str, con: sqlite3.Connection | None = None) -> str | None:
    con = con or conectar()
    fila = con.execute("SELECT estado FROM ordenes WHERE id_orden = ?", (id_orden,)).fetchone()
    return fila["estado"] if fila else None


def cambiar_estado(id_orden: str, estado: str, con: sqlite3.Connection | None = None,
                   destinatario: str | None = None) -> None:
    con = con or conectar()
    if destinatario:
        con.execute("UPDATE ordenes SET estado = ?, destinatario = ?, actualizada = ? WHERE id_orden = ?",
                    (estado, destinatario, _ahora(), id_orden))
    else:
        con.execute("UPDATE ordenes SET estado = ?, actualizada = ? WHERE id_orden = ?",
                    (estado, _ahora(), id_orden))
    con.commit()


def despachar_cola(enviar: Callable[[dict], None], con: sqlite3.Connection | None = None) -> dict:
    """Envía las órdenes aprobadas que quedaron en_cola. `enviar(orden)` lanza excepción si no pudo
    (sin red, Zapier caído): la orden sigue en_cola. Idempotencia: solo sale lo que está en_cola y
    se marca enviada en cuanto sale; una orden enviada nunca vuelve a la cola."""
    con = con or conectar()
    resultado = {"enviadas": [], "siguen_en_cola": [], "errores": {}}
    for fila in con.execute("SELECT * FROM ordenes WHERE estado = 'en_cola' ORDER BY creada").fetchall():
        try:
            enviar(dict(fila))
        except Exception as e:
            resultado["siguen_en_cola"].append(fila["id_orden"])
            resultado["errores"][fila["id_orden"]] = f"{type(e).__name__}: {str(e)[:160]}"
            continue
        cambiar_estado(fila["id_orden"], "enviada", con)
        resultado["enviadas"].append(fila["id_orden"])
    return resultado
