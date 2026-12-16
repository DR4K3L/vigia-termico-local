"""Prueba rápida de OVMS antes de conectar el agente: responde y devuelve tool_calls.

Uso:  python scripts/probar_ovms.py
"""
import sys
import time
from pathlib import Path

from openai import OpenAI

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vigia import config  # noqa: E402
from vigia.modelo_local import url_ovms  # noqa: E402

cliente = OpenAI(base_url=url_ovms(), api_key="no-se-usa")

herramienta = {
    "type": "function",
    "function": {
        "name": "buscar_procedimiento",
        "description": "ÚSAME para consultar las reglas K01–K12 de mantenimiento (umbrales, sensores).",
        "parameters": {"type": "object",
                       "properties": {"tema": {"type": "string"}},
                       "required": ["tema"]},
    },
}

t0 = time.perf_counter()
r = cliente.chat.completions.create(
    model=config.OVMS_MODELO,
    temperature=0,
    max_tokens=200,
    messages=[{"role": "system", "content": "Eres el Vigía Térmico. Usa herramientas cuando necesites una regla."},
              {"role": "user", "content": "El C07 está en ALARMA. ¿Cuál es el umbral de temperatura según el procedimiento?"}],
    tools=[herramienta],
)
dt = time.perf_counter() - t0
m = r.choices[0].message
print(f"Latencia: {dt:.1f} s · tokens de salida: {r.usage.completion_tokens if r.usage else '?'}")
print("tool_calls:", [(t.function.name, t.function.arguments) for t in (m.tool_calls or [])])
print("content   :", (m.content or "")[:300])
if not m.tool_calls and "<tool_call>" in (m.content or ""):
    print("AVISO: la llamada llegó como texto. Revisa que OVMS se haya iniciado con --tool_parser hermes3.")
