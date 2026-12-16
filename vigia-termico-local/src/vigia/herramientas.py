"""Seis herramientas con esquema de entrada (Pydantic) y docstrings claros.

El modelo elige leyendo nombre y descripción: por eso cada docstring dice
cuándo usarla y cuándo NO. Ninguna herramienta corta ni energiza circuitos.

U5 (local-first): lecturas y órdenes viven en SQLite local (almacen_local); solo el envío
de una orden aprobada sale de la máquina (Gmail vía Zapier MCP, o la bandeja local en
VIGIA_MODO=local). Sin red, la orden aprobada queda «en_cola» y se envía con
`python main.py despachar`.
"""
from __future__ import annotations

import json
from datetime import datetime

import requests
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from . import almacen_local, config, detector
from .politica import destinatario_mantenimiento, redactar

DATOS = config.RAIZ / "data"
CIRCUITO = Field(..., pattern=r"^C(0[1-9]|1[0-9]|20)$", description="Circuito C01–C20")


# ---------- 1. Herramienta propia: detector determinista (nivel 1) ----------
class DetectarArgs(BaseModel):
    circuito: str = CIRCUITO
    lecturas: list[dict] = Field(..., min_length=5, max_length=5,
                                 description="5 lecturas con temperatura_C, corriente_A, carga_pct")


@tool(args_schema=DetectarArgs)
def detectar_estado(circuito: str, lecturas: list[dict]) -> str:
    """ÚSAME para clasificar una ventana de 5 lecturas de un circuito en NORMAL, RIESGO,
    ALARMA, VERIFICAR_SENSOR o SIN_DATOS. NO me uses para adivinar un estado sin lecturas."""
    try:
        return json.dumps(detector.detectar_estado(circuito, lecturas), ensure_ascii=False)
    except detector.LecturaInvalida as e:
        return f"LECTURA_RECHAZADA: {e}"


# ---------- 2. Lecturas históricas (hoja lecturas_oro, ahora en SQLite local) (nivel 1) ----------
class LecturasArgs(BaseModel):
    circuito: str = CIRCUITO
    desde: str = Field(..., description="Fecha-hora ISO, p. ej. 2026-10-14T00:00")
    hasta: str = Field(..., description="Fecha-hora ISO, posterior a 'desde'")


@tool(args_schema=LecturasArgs)
def leer_lecturas(circuito: str, desde: str, hasta: str) -> str:
    """ÚSAME para obtener promedio, máximo y alarmas de UN circuito en un rango de
    fechas (hoja lecturas_oro). NO me uses para el clima ni para procedimientos."""
    try:
        d, h = datetime.fromisoformat(desde), datetime.fromisoformat(hasta)
    except ValueError:
        return "ARGUMENTO_INVALIDO: fecha con formato no ISO o inexistente"
    if d >= h:
        return "ARGUMENTO_INVALIDO: 'desde' debe ser anterior a 'hasta'"
    return redactar(almacen_local.resumen_lecturas(circuito, d.isoformat(timespec="minutes"),
                                                   h.isoformat(timespec="minutes")))


# ---------- 3. Clima ambiente en Fresnillo, Open-Meteo HTTP (nivel 1) ----------
@tool
def clima_fresnillo() -> str:
    """ÚSAME para conocer la temperatura y humedad ambiente actuales en Fresnillo, como
    contexto de una alarma. NO me uses para la temperatura de un circuito."""
    url = "https://api.open-meteo.com/v1/forecast"
    params = {"latitude": 23.17, "longitude": -102.87,
              "current": "temperature_2m,relative_humidity_2m"}
    for intento in range(3):
        try:
            r = requests.get(url, params=params, timeout=8)
            r.raise_for_status()
            actual = r.json()["current"]
            return json.dumps({"temperatura_ambiente_C": actual["temperature_2m"],
                               "humedad_pct": actual["relative_humidity_2m"],
                               "hora": actual["time"], "fuente": "Open-Meteo"})
        except (requests.RequestException, OSError, KeyError, ValueError):
            continue                       # sin red o salida denegada por la guardia
    return "SIN_RED: no tengo el dato de clima (sin red o salida no permitida). Continúa sin él."


# ---------- 4. Base de conocimiento local (nivel 1) ----------
class ProcArgs(BaseModel):
    tema: str = Field(..., min_length=3, max_length=80, description="p. ej. 'umbral', 'sensor'")


@tool(args_schema=ProcArgs)
def buscar_procedimiento(tema: str) -> str:
    """ÚSAME para citar una regla K01–K12 (umbral, regla del árbol, verificar sensor,
    autonomía). Devuelve la regla y su fuente. NO inventes reglas que no devuelva."""
    reglas = json.loads((DATOS / "base_conocimiento.json").read_text(encoding="utf-8"))
    t = tema.lower()
    hallados = [r for r in reglas if t in r["regla"].lower() or t in r["tema"].lower()]
    return json.dumps(hallados[:3], ensure_ascii=False) if hallados else "No tengo ese dato en las fuentes cargadas."


# ---------- 5. Borrador de orden (pestaña «ordenes», ahora en SQLite local) (nivel 2) ----------
class BorradorArgs(BaseModel):
    circuito: str = CIRCUITO
    prioridad: str = Field(..., description="alta, media o baja")
    resumen: str = Field(..., min_length=10, max_length=600, description="Evidencia y acción sugerida")


@tool(args_schema=BorradorArgs)
def guardar_borrador_orden(circuito: str, prioridad: str, resumen: str) -> str:
    """ÚSAME solo cuando el estado sea ALARMA o RIESGO, para guardar un BORRADOR de orden de
    inspección (pendiente_aprobacion). No envía nada. Devuelve el id_orden."""
    id_orden = f"OT-{circuito}-{datetime.now():%Y%m%d%H%M}"
    return almacen_local.guardar_borrador(id_orden, circuito, prioridad.lower(), resumen)


# ---------- 6. Envío de la orden (nivel 3, irreversible) con cola sin red ----------
class EnviarArgs(BaseModel):
    id_orden: str = Field(..., pattern=r"^OT-C(0[1-9]|1[0-9]|20)-\d{12}$")
    destinatario: str = Field(..., description="Correo de mantenimiento registrado")


def enviar_correo(orden: dict) -> None:
    """Efecto externo real. Lanza excepción si no salió (la orden sigue en_cola).
    La sesión MCP se abre AQUÍ, no al arrancar: sin red, el agente sigue funcionando."""
    destinatario = orden.get("destinatario") or destinatario_mantenimiento()
    asunto = f"[Vigía Térmico] Orden de inspección {orden['id_orden']}"
    cuerpo = (f"Se aprobó la orden {orden['id_orden']} ({orden['circuito']}, prioridad {orden['prioridad']}).\n"
              f"{orden['resumen']}")
    if config.MODO == "local":
        with open(config.BANDEJA, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M} | {destinatario} | {asunto}\n")
        return
    from .mcp_cliente import llamar          # import diferido: solo si de verdad se envía
    # reintentos=1: un reintento podría duplicar un correo ya enviado
    llamar("gmail_enviar", reintentos=1, destinatario=destinatario, asunto=asunto, cuerpo=cuerpo)


@tool(args_schema=EnviarArgs)
def enviar_orden_mantenimiento(id_orden: str, destinatario: str) -> str:
    """ÚSAME solo para enviar a mantenimiento una orden YA guardada como borrador. Siempre
    espera la aprobación del supervisor. NO la uses para avisos generales."""
    estado = almacen_local.estado_orden(id_orden)
    if estado is None:
        return f"ARGUMENTO_INVALIDO: {id_orden} no existe como borrador"
    if estado in ("en_cola", "enviada"):
        return f"BLOQUEADO: {id_orden} ya está {estado} (idempotencia)"
    almacen_local.cambiar_estado(id_orden, "en_cola", destinatario=destinatario)
    r = almacen_local.despachar_cola(enviar_correo)
    if id_orden in r["enviadas"]:
        return f"ORDEN_ENVIADA {id_orden}"
    motivo = r["errores"].get(id_orden, "sin red")
    return (f"EN_COLA {id_orden}: aprobada pero no salió ({motivo}). "
            "Se enviará una sola vez con: python main.py despachar")


HERRAMIENTAS = [detectar_estado, leer_lecturas, clima_fresnillo, buscar_procedimiento,
                guardar_borrador_orden, enviar_orden_mantenimiento]
POR_NOMBRE = {h.name: h for h in HERRAMIENTAS}
