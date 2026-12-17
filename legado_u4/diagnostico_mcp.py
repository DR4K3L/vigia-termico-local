"""Diagnóstico del servidor Zapier MCP.

  python diagnostico_mcp.py            # lista herramientas, sus argumentos y revisa los alias
  python diagnostico_mcp.py --probar   # además intenta agregar una fila de prueba en 'ordenes'
"""
import asyncio
import json
import sys
import traceback

sys.path.insert(0, "src")
from vigia.mcp_cliente import CONFIG, ServicioNoDisponible, _cliente, resolver  # noqa: E402


async def main() -> None:
    tools = await _cliente().get_tools()
    disponibles = {t.name: t for t in tools}
    print(f"{len(tools)} herramientas expuestas por el servidor:")
    for t in tools:
        print(f"\n- {t.name}\n  argumentos: {json.dumps(t.args, ensure_ascii=False)[:700]}")
    print("\nRevisión de los alias de mcp_servers.json:")
    resueltas = {}
    for alias in CONFIG["alias"]:
        try:
            resueltas[alias] = resolver(alias, disponibles)
            print(f"  {alias:15} -> {resueltas[alias].name}  OK")
        except ServicioNoDisponible as e:
            print(f"  {alias:15} -> PROBLEMA: {e}")
    if "--probar" in sys.argv and "sheets_agregar" in resueltas:
        a = CONFIG["alias"]["sheets_agregar"]
        valores = json.dumps({"id_orden": "OT-C99-PRUEBA", "circuito": "C99", "estado": "prueba"})
        entrada = {"instructions": a["plantilla"].format(hoja="ordenes", valores=valores), **a.get("args_extra", {})}
        print(f"\nProbando {resueltas['sheets_agregar'].name} con {entrada}")
        try:
            print("RESULTADO:", str(await resueltas["sheets_agregar"].ainvoke(entrada))[:2000])
        except Exception:
            traceback.print_exc()


asyncio.run(main())
