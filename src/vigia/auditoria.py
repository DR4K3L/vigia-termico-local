"""Log de auditoría estructurado (JSON Lines) · Vigía Térmico local U5.

Cada decisión (veredicto de política, salida de red, aprobación, llamada al modelo)
se escribe como una línea JSON en logs/auditoria.jsonl. Los textos pasan por un
enmascarado de correos y números largos. logs/ está en .gitignore.
"""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[2]
RUTA_LOG = Path(os.getenv("VIGIA_LOG_AUDITORIA", str(RAIZ / "logs" / "auditoria.jsonl")))
_candado = threading.Lock()

_RE_CORREO = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_RE_NUMERO_LARGO = re.compile(r"\b(?:\d[ -]?){13,16}\b")


def enmascarar(valor: Any) -> Any:
    """Enmascara correos y números de 13 a 16 dígitos en textos, listas y dicts."""
    if isinstance(valor, str):
        valor = _RE_CORREO.sub("<correo>", valor)
        return _RE_NUMERO_LARGO.sub("<numero>", valor)
    if isinstance(valor, dict):
        return {k: enmascarar(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple, set)):
        return [enmascarar(v) for v in valor]
    return valor


def registrar(evento: dict[str, Any]) -> dict[str, Any]:
    """Agrega una línea al log. Nunca lanza excepción: la auditoría no debe tumbar al agente."""
    linea = {"ts": datetime.now().astimezone().isoformat(timespec="seconds")}
    linea.update(enmascarar(evento))
    try:
        RUTA_LOG.parent.mkdir(parents=True, exist_ok=True)
        with _candado, RUTA_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(linea, ensure_ascii=False, default=str) + "\n")
    except OSError as e:
        print(f"[auditoria] no se pudo escribir el log: {e}")
    return linea


def leer(ultimas: int | None = None) -> list[dict[str, Any]]:
    if not RUTA_LOG.exists():
        return []
    with RUTA_LOG.open(encoding="utf-8") as f:
        filas = [json.loads(l) for l in f if l.strip()]
    return filas[-ultimas:] if ultimas else filas
