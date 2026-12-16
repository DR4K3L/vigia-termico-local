"""Detector térmico determinista (sin IA).

Herramienta propia del proyecto: decide el estado de un circuito a partir de
una ventana de 5 lecturas. La IA nunca decide lo que tiene una sola respuesta
correcta; solo interpreta y redacta.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

UMBRAL_ALARMA_C = 70.0        # K01: umbral duro de alarma
ARBOL_TEMP_PROM_C = 60.0      # K02: regla del árbol (prom. 5 min)
ARBOL_CORRIENTE_A = 81.0      # K02: regla del árbol (corriente prom.)
SENSOR_MAX_A = 200.0          # K05: corriente físicamente dudosa
SENSOR_MAX_CARGA = 100.0      # K05: carga > 100 % = sensor a verificar
VENTANA = 5
DEDUP_MIN = 30                # agrupar incidentes del mismo circuito en 30 min

CIRCUITO_RE = re.compile(r"^C(0[1-9]|1[0-9]|20)$")
ESTADOS = ("NORMAL", "RIESGO", "ALARMA", "VERIFICAR_SENSOR", "SIN_DATOS")


class LecturaInvalida(ValueError):
    """Entrada malformada: se rechaza con motivo, nunca se adivina."""


def _numero(valor: Any, campo: str) -> float | None:
    if valor is None or valor == "":
        return None                      # faltante: se arrastra después
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise LecturaInvalida(f"{campo} no es numérico")
    return float(valor)


def validar_ventana(circuito: str, lecturas: list[dict]) -> list[dict]:
    """Valida tipos y longitud; arrastra la última lectura válida si falta un dato."""
    if not isinstance(circuito, str) or not CIRCUITO_RE.match(circuito.strip().upper()):
        raise LecturaInvalida("circuito fuera de C01–C20")
    if not isinstance(lecturas, list) or len(lecturas) != VENTANA:
        raise LecturaInvalida(f"se esperaban {VENTANA} lecturas")
    limpias, ultima = [], {}
    for i, lec in enumerate(lecturas):
        if not isinstance(lec, dict):
            raise LecturaInvalida(f"lectura {i} no es un objeto")
        fila = {}
        for campo in ("temperatura_C", "corriente_A", "carga_pct"):
            v = _numero(lec.get(campo), campo)
            if v is None:
                v = ultima.get(campo)    # arrastre (None si nunca hubo dato)
                fila[f"{campo}_faltante"] = True
            fila[campo] = v
        ultima = {k: v for k, v in fila.items() if v is not None and not k.endswith("_faltante")}
        limpias.append(fila)
    return limpias


def detectar_estado(circuito: str, lecturas: list[dict]) -> dict:
    """Devuelve estado, evidencia (t5, i5, actual) y número de faltantes."""
    filas = validar_ventana(circuito, lecturas)
    temps = [f["temperatura_C"] for f in filas if f["temperatura_C"] is not None]
    corrs = [f["corriente_A"] for f in filas if f["corriente_A"] is not None]
    cargas = [f["carga_pct"] for f in filas if f["carga_pct"] is not None]
    faltantes = sum(1 for f in filas if f.get("temperatura_C_faltante"))
    if not temps:
        return {"circuito": circuito, "estado": "SIN_DATOS", "faltantes": faltantes}

    t5 = round(sum(temps) / len(temps), 2)
    i5 = round(sum(corrs) / len(corrs), 2) if corrs else 0.0
    actual = temps[-1]
    if actual > UMBRAL_ALARMA_C or t5 > UMBRAL_ALARMA_C:
        estado = "ALARMA"                               # la seguridad va primero
    elif any(c > SENSOR_MAX_A for c in corrs) or any(c > SENSOR_MAX_CARGA for c in cargas):
        estado = "VERIFICAR_SENSOR"
    elif t5 > ARBOL_TEMP_PROM_C and i5 > ARBOL_CORRIENTE_A:
        estado = "RIESGO"
    else:
        estado = "NORMAL"
    return {"circuito": circuito, "estado": estado, "t5": t5, "i5": i5,
            "actual": actual, "max_corriente": max(corrs) if corrs else None,
            "faltantes": faltantes}


def es_duplicado(circuito: str, momento: datetime, abiertos: list[dict]) -> bool:
    """True si ya hay un incidente abierto del circuito en los últimos 30 min."""
    for inc in abiertos:
        if inc["circuito"] == circuito and momento - inc["inicio"] <= timedelta(minutes=DEDUP_MIN):
            return True
    return False
