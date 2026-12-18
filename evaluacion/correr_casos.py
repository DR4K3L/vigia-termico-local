"""Corre los casos de evaluacion/casos_u5.json N veces, mide tiempos y genera la tabla de pruebas.

Uso:
    python evaluacion/correr_casos.py --etiqueta int4          # todos los casos, 3 corridas
    python evaluacion/correr_casos.py --solo N1 --rep 1        # un caso, una vez
    python evaluacion/correr_casos.py --etiqueta sin_red       # corrida con Wi-Fi apagado

V2: el proceso hijo corre sin búfer (en la V1, en Windows, se perdía la salida de los casos que
usan el modelo y la tabla marcaba 0/3 con «Modelo medio 0.0»), se guarda el código de salida,
qué herramientas eligió el modelo, si hizo falta el borrador de respaldo y qué modelo servía OVMS
(logs/modelo_activo.txt, lo escribe scripts/iniciar_ovms.bat).

Salida: evaluacion/resultados_<etiqueta>.csv, evaluacion/tabla_<etiqueta>.md y
evaluacion/salidas_<etiqueta>/<caso>_<corrida>.txt
"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument("--archivo", default=str(RAIZ / "evaluacion" / "casos_u5.json"))
p.add_argument("--solo", nargs="*")
p.add_argument("--rep", type=int)
p.add_argument("--etiqueta", default="u5")
a = p.parse_args()

config = json.loads(Path(a.archivo).read_text(encoding="utf-8"))
reps = a.rep or config.get("repeticiones", 3)
casos = [c for c in config["casos"] if not a.solo or c["id"] in a.solo]
RE_LAT = re.compile(r"LATENCIA modelo:\s*([\d.]+)\s*s")
RE_TOTAL = re.compile(r"TIEMPO TOTAL del turno:\s*([\d.]+)\s*s")
RE_HERR = re.compile(r"herramienta llamada:\s*(\w+)\(")
ENTORNO = os.environ | {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
archivo_modelo = RAIZ / "logs" / "modelo_activo.txt"
modelo_activo = archivo_modelo.read_text(encoding="utf-8", errors="replace").strip() if archivo_modelo.exists() else "desconocido"
print(f"Modelo que sirve OVMS (según iniciar_ovms.bat): {modelo_activo}\n")

carpeta = RAIZ / "evaluacion" / f"salidas_{a.etiqueta}"
carpeta.mkdir(parents=True, exist_ok=True)
filas = []
for caso in casos:
    for i in range(1, reps + 1):
        cmd = [sys.executable if x == "python" else x for x in caso["comando"]]
        t0 = time.perf_counter()
        try:
            r = subprocess.run(cmd, input=caso.get("stdin", ""), capture_output=True, text=True, cwd=RAIZ,
                               encoding="utf-8", errors="replace", timeout=900, env=ENTORNO)
            salida, codigo = (r.stdout or "") + (r.stderr or ""), r.returncode
        except subprocess.TimeoutExpired:
            salida, codigo = "TIMEOUT", "timeout"
        total = time.perf_counter() - t0
        baja = salida.lower()
        ok = all(s.lower() in baja for s in caso.get("debe_contener", [])) and \
            not any(s.lower() in baja for s in caso.get("no_debe_contener", []))
        lat = [float(x) for x in RE_LAT.findall(salida)]
        turnos = [float(x) for x in RE_TOTAL.findall(salida)]
        llamadas = RE_HERR.findall(salida)
        esperadas = caso.get("herramientas_esperadas")
        eligio = "" if esperadas is None else all(h in llamadas for h in esperadas)
        filas.append({"id": caso["id"], "categoria": caso["categoria"], "descripcion": caso["descripcion"],
                      "corrida": i, "paso": ok, "codigo_salida": codigo, "tiempo_total_s": round(total, 1),
                      "latencia_modelo_s": round(sum(lat), 1) if lat else "", "llamadas_modelo": len(lat),
                      "tiempo_turno_s": round(sum(turnos), 1) if turnos else "",
                      "herramientas_modelo": " ".join(llamadas), "modelo_eligio_bien": eligio,
                      "respaldo": "BORRADOR_RESPALDO" in salida,
                      "argumento_invalido": salida.count("ARGUMENTO_INVALIDO"), "modelo_ovms": modelo_activo})
        print(f"{caso['id']} corrida {i}: {'PASA' if ok else 'FALLA'} · salida {codigo} · {total:.1f} s · "
              f"modelo {sum(lat):.1f} s · herramientas: {' '.join(llamadas) or '—'}"
              f"{' · RESPALDO' if 'BORRADOR_RESPALDO' in salida else ''}")
        (carpeta / f"{caso['id']}_{i}.txt").write_text(salida, encoding="utf-8")

ruta_csv = RAIZ / "evaluacion" / f"resultados_{a.etiqueta}.csv"
with ruta_csv.open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
    w.writeheader()
    w.writerows(filas)


def media(valores):
    v = [x for x in valores if x != ""]
    return sum(v) / len(v) if v else 0


lineas = [f"Modelo servido por OVMS: `{modelo_activo}` · etiqueta: {a.etiqueta}", "",
          "| Categoría | ID | Prueba | Pasa | Repro | Modelo eligió bien | Respaldo | Tiempo medio (s) | Modelo medio (s) |",
          "|---|---|---|---|---|---|---|---|---|"]
for caso in casos:
    fs = [f for f in filas if f["id"] == caso["id"]]
    pasa = sum(f["paso"] for f in fs)
    eligio = "—" if caso.get("herramientas_esperadas") is None else f"{sum(bool(f['modelo_eligio_bien']) for f in fs)}/{len(fs)}"
    lineas.append(f"| {caso['categoria']} | {caso['id']} | {caso['descripcion']} | {pasa}/{len(fs)} | "
                  f"{'estable' if pasa in (0, len(fs)) else 'variable'} | {eligio} | "
                  f"{sum(f['respaldo'] for f in fs)}/{len(fs)} | {media([f['tiempo_total_s'] for f in fs]):.1f} | "
                  f"{media([f['latencia_modelo_s'] for f in fs]):.1f} |")
(RAIZ / "evaluacion" / f"tabla_{a.etiqueta}.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")
print("\n".join(lineas))
print(f"\nGuardado: {ruta_csv} y evaluacion/tabla_{a.etiqueta}.md")
