"""Modelo local servido por OVMS en 127.0.0.1 · Vigía Térmico local U5.

Sustituye a Gemini 3.5 Flash-Lite y al respaldo de Groq de la U4. OVMS expone una API
compatible con OpenAI, así que se usa ChatOpenAI con base_url local. La URL sale del bloque
«bloqueado» de politica.yaml; el nombre del modelo es el --model_name de OVMS (vigia-qwen).
"""
from __future__ import annotations

import json
import re
import time
import uuid

from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI

from . import config
from .auditoria import registrar
from .politica_config import leer_yaml

URL_OVMS_POR_DEFECTO = "http://127.0.0.1:8000/v3"


class OVMSNoDisponible(RuntimeError):
    pass


def url_ovms() -> str:
    try:
        return leer_yaml()["bloqueado"]["modelo_base_url"]
    except Exception:
        return URL_OVMS_POR_DEFECTO


def crear_modelo(base_url: str | None = None) -> ChatOpenAI:
    return ChatOpenAI(
        base_url=base_url or url_ovms(),
        api_key="no-se-usa",                 # OVMS local no pide llave
        model=config.OVMS_MODELO,
        temperature=0,                       # repetibilidad para las pruebas
        max_tokens=config.MAX_TOKENS,
        timeout=config.TIMEOUT_MODELO_S,     # CPU: el primer turno puede tardar
        max_retries=1,
    )


_RE_TOOL_CALL = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)


def rescatar_tool_calls(respuesta: AIMessage) -> AIMessage:
    """Si la llamada llegó como texto (<tool_call>{...}</tool_call>) en lugar de tool_calls
    —p. ej. OVMS sin --tool_parser—, la convierte. Ajuste del caso fallido (sección 4)."""
    if getattr(respuesta, "tool_calls", None) or not isinstance(respuesta.content, str):
        return respuesta
    llamadas = []
    for bloque in _RE_TOOL_CALL.findall(respuesta.content):
        try:
            datos = json.loads(bloque)
        except json.JSONDecodeError:
            continue
        llamadas.append({"name": datos.get("name", ""), "args": datos.get("arguments", {}) or {},
                         "id": f"rescate_{uuid.uuid4().hex[:8]}", "type": "tool_call"})
    if not llamadas:
        return respuesta
    registrar({"evento": "modelo", "aviso": "tool_calls_rescatados_de_texto", "n": len(llamadas)})
    return AIMessage(content=_RE_TOOL_CALL.sub("", respuesta.content).strip(), tool_calls=llamadas)


def invocar_medido(modelo, mensajes, hilo: str = "?", rescatar: bool = True) -> AIMessage:
    """Llama al modelo, mide la latencia, la imprime y la deja en la auditoría."""
    t0 = time.perf_counter()
    try:
        respuesta = modelo.invoke(mensajes)
    except Exception as e:                    # conexión rechazada, timeout, etc.
        registrar({"evento": "modelo", "hilo": hilo, "error": f"{type(e).__name__}: {str(e)[:200]}"})
        raise OVMSNoDisponible(
            f"El modelo local no respondió ({type(e).__name__}). ¿Está OVMS corriendo en 127.0.0.1:8000? "
            "Ejecuta scripts\\iniciar_ovms.bat y vuelve a intentar.") from e
    dt = time.perf_counter() - t0
    if rescatar:
        respuesta = rescatar_tool_calls(respuesta)
    uso = getattr(respuesta, "usage_metadata", None) or {}
    tokens = uso.get("output_tokens")
    extra = f" · {tokens} tokens · {tokens / dt:.1f} tok/s" if tokens else ""
    print(f"  ⏱ LATENCIA modelo: {dt:.1f} s{extra}")
    registrar({"evento": "modelo", "hilo": hilo, "latencia_s": round(dt, 2), "tokens_salida": tokens,
               "tool_calls": [t["name"] for t in (getattr(respuesta, "tool_calls", None) or [])]})
    return respuesta
