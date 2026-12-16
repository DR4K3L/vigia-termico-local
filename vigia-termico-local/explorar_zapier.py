"""Explora tu servidor Zapier MCP (solo LEE: no ejecuta ni habilita nada).

  python explorar_zapier.py             # apps, acciones habilitadas y cuentas conectadas
  python explorar_zapier.py --acciones  # parámetros de cada acción; con VIGIA_SHEET_ID en .env,
                                        # también los ids de las pestañas y las columnas
Resultado completo en docs/zapier_exploracion.txt
"""
import asyncio
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, "src")
from vigia.mcp_cliente import _cliente  # noqa: E402

SHEETS, GMAIL = "GoogleSheetsV2CLIAPI", "GoogleMailV2CLIAPI"


async def llamar(tools: dict, nombre: str, args: dict) -> str:
    try:
        r = await tools[nombre].ainvoke(args)
        if isinstance(r, list):          # bloques de contenido MCP → solo su texto
            r = "\n".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in r)
        return r if isinstance(r, str) else json.dumps(r, ensure_ascii=False, default=str)
    except Exception as e:
        return f"ERROR {type(e).__name__}: {e}"


def bonito(texto: str) -> str:
    try:
        return json.dumps(json.loads(texto), ensure_ascii=False, indent=1)
    except ValueError:
        return texto


def buscar_valor(texto: str, etiqueta: str):
    """Busca en el JSON una opción cuyo texto sea 'etiqueta' y devuelve su value/id/key."""
    try:
        datos = json.loads(texto)
    except ValueError:
        return None
    pila = [datos]
    while pila:
        x = pila.pop()
        if isinstance(x, dict):
            textos = [str(v).strip().lower() for v in x.values() if isinstance(v, (str, int))]
            if etiqueta.lower() in textos:
                for campo in ("value", "id", "key"):
                    if campo in x and str(x[campo]).strip().lower() != etiqueta.lower():
                        return x[campo]
            pila.extend(x.values())
        elif isinstance(x, list):
            pila.extend(x)
    return None


async def main() -> None:
    from dotenv import load_dotenv
    load_dotenv()
    tools = {t.name: t for t in await _cliente().get_tools()}
    salida = []
    if "--acciones" not in sys.argv:
        for api in (SHEETS, GMAIL):
            salida += [f"===== inspect_zapier_actions({api}) =====",
                       bonito(await llamar(tools, "inspect_zapier_actions", {"selected_api": api}))]
    else:
        for api, accion in ((SHEETS, "add_row"), (SHEETS, "find_many_rows"), (GMAIL, "message")):
            salida += [f"===== parámetros de {api}.{accion} =====",
                       bonito(await llamar(tools, "inspect_zapier_actions", {"selected_api": api, "action": accion}))]
        hoja = os.getenv("VIGIA_SHEET_ID", "").strip()
        if not hoja:
            salida.append("\n>>> Pon VIGIA_SHEET_ID en .env (texto entre /d/ y /edit en la URL de la hoja) y vuelve a correr.")
        else:
            r = await llamar(tools, "inspect_zapier_actions",
                             {"selected_api": SHEETS, "action": "add_row", "params": {"spreadsheet": hoja}})
            salida += ["===== pestañas de la hoja (add_row con spreadsheet) =====", bonito(r)]
            ids = {n: buscar_valor(r, n) for n in ("ordenes", "lecturas_oro")}
            salida.append(f"\n>>> ids detectados: {ids}")
            if ids["ordenes"] is not None:
                r2 = await llamar(tools, "inspect_zapier_actions",
                                  {"selected_api": SHEETS, "action": "add_row",
                                   "params": {"spreadsheet": hoja, "worksheet": str(ids["ordenes"])}})
                salida += ["===== columnas de 'ordenes' =====", bonito(r2)]
                cols = sorted(set(re.findall(r"COL\$[A-Z]+", r2)))
                salida.append(f"\n>>> columnas detectadas: {cols}")
            salida.append("\n>>> Líneas sugeridas para tu .env:")
            salida.append(f"VIGIA_WS_ORDENES={ids['ordenes'] if ids['ordenes'] is not None else '???'}")
            salida.append(f"VIGIA_WS_LECTURAS={ids['lecturas_oro'] if ids['lecturas_oro'] is not None else '???'}")
    texto = "\n".join(salida)
    ruta = Path("docs") / "zapier_exploracion.txt"
    ruta.parent.mkdir(exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")
    print(texto[-2500:])
    print(f"\n... resultado completo ({len(texto)} caracteres) en {ruta}")


asyncio.run(main())
