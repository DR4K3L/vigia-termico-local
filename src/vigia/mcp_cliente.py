"""Cliente MCP (Zapier MCP, servidor en línea por Streamable HTTP).

Tu servidor Zapier expone herramientas GENÉRICAS (execute_zapier_read_action /
execute_zapier_write_action). El modelo nunca las ve: las usan las herramientas
propias por medio de alias, y cada alias fija app, acción y tool_name en
mcp_servers.json. Así el modelo no puede ejecutar otra acción de Zapier
(mínimo privilegio) aunque el servidor tenga 42 herramientas.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sys
import time

from langchain_mcp_adapters.client import MultiServerMCPClient

from .config import RAIZ, requerir

# "Session termination failed: 404" es un aviso inofensivo al cerrar la sesión con Zapier
logging.getLogger("mcp").setLevel(logging.ERROR)

CONFIG = json.loads((RAIZ / "mcp_servers.json").read_text(encoding="utf-8"))
GENERICAS = {"read": "execute_zapier_read_action", "write": "execute_zapier_write_action"}
_disponibles: dict | None = None


class ServicioNoDisponible(RuntimeError):
    pass


def _cliente() -> MultiServerMCPClient:
    conexiones = {}
    for nombre, s in CONFIG["servidores"].items():
        conexiones[nombre] = {
            "transport": s["transport"],
            "url": requerir(s["url_env"]),
            "headers": {"Authorization": f"Bearer {requerir(s['token_env'])}"},
        }
    return MultiServerMCPClient(conexiones)


def _rellenar(plantilla, valores: dict):
    """${VAR} → .env ; {campo} → valor de la herramienta. Falla claro si falta algo."""
    if isinstance(plantilla, list):                 # p. ej. Gmail "to" es una lista
        return [_rellenar(x, valores) for x in plantilla]
    if not isinstance(plantilla, str):
        return plantilla
    def env(m):
        v = os.getenv(m.group(1), "").strip()
        if not v:
            raise ServicioNoDisponible(f"falta {m.group(1)} en .env (corre: python explorar_zapier.py --acciones)")
        return v
    texto = re.sub(r"\$\{(\w+)\}", env, plantilla)
    return re.sub(r"\{(\w+)\}", lambda m: str(valores.get(m.group(1), "")), texto)


def construir_entrada(alias: str, valores: dict) -> tuple[str, dict]:
    """Devuelve (nombre de la herramienta MCP, argumentos) para un alias."""
    a = CONFIG["alias"][alias]
    if a.get("modo") == "execute":
        params = {k: _rellenar(v, valores) for k, v in a["params"].items()}
        return GENERICAS[a["tipo"]], {"selected_api": a["selected_api"], "action": a["action"],
                                      "tool_name": a["tool_name"], "params": params}
    # modo antiguo: una herramienta MCP por acción que recibe instrucciones en texto
    return a["herramienta"], {"instructions": a["plantilla"].format(**valores), **a.get("args_extra", {})}


def resolver(alias: str, disponibles: dict):
    a = CONFIG["alias"][alias]
    nombre = GENERICAS[a["tipo"]] if a.get("modo") == "execute" else a["herramienta"]
    if nombre in disponibles:
        return disponibles[nombre]
    raise ServicioNoDisponible(f"el servidor no expone '{nombre}' (alias {alias}). "
                               f"Disponibles: {sorted(disponibles)[:15]}…")


async def _cargar() -> dict:
    global _disponibles
    if _disponibles is None:
        _disponibles = {t.name: t for t in await _cliente().get_tools()}
    return _disponibles


def _es_error(texto: str) -> bool:
    """True solo si la respuesta de Zapier trae un error real (no un campo "error": null)."""
    try:
        datos = json.loads(texto)
    except (TypeError, ValueError):
        return False
    for d in (datos if isinstance(datos, list) else [datos]):
        if not isinstance(d, dict):
            continue
        if d.get("isError") or d.get("error") or d.get("status") == "error" or d.get("success") is False:
            return True
        if d.get("type") == "text" and _es_error(d.get("text", "")):   # bloque de contenido MCP
            return True
    return False


def llamar(alias: str, reintentos: int = 3, **valores) -> str:
    """Llama una acción de Zapier por alias con reintento y espera exponencial."""
    nombre, entrada = construir_entrada(alias, valores)      # error de .env: sin reintentos
    ultimo_error = None
    for intento in range(1, reintentos + 1):
        try:
            disponibles = asyncio.run(_cargar())
            if nombre not in disponibles:
                raise ServicioNoDisponible(f"el servidor no expone '{nombre}' (alias {alias})")
            r = asyncio.run(disponibles[nombre].ainvoke(entrada))
            texto = r if isinstance(r, str) else json.dumps(r, ensure_ascii=False, default=str)
            if _es_error(texto):
                raise RuntimeError(f"Zapier respondió con error: {texto[:500]}")
            return texto
        except ServicioNoDisponible:
            raise
        except Exception as e:                 # red, 429, 5xx, timeout, parámetros
            ultimo_error = f"{type(e).__name__}: {e}"
            print(f"  ⚠ MCP {alias} intento {intento}: {ultimo_error[:400]}")
            if intento < reintentos:
                time.sleep(2 ** intento)
    raise ServicioNoDisponible(f"MCP {alias} falló {reintentos} veces: {ultimo_error}")


if __name__ == "__main__" and "--listar" in sys.argv:
    for t in asyncio.run(_cliente().get_tools()):
        print(f"- {t.name}: {t.description[:90]}")
