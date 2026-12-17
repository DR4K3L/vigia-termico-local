"""Corre los casos de evaluacion/casos_u5.json N veces, mide tiempos y genera la tabla de pruebas.

Uso:
    python evaluacion/correr_casos.py                      # todos los casos
    python evaluacion/correr_casos.py --solo C1 --rep 1    # un caso, una vez
    python evaluacion/correr_casos.py --etiqueta sin_red   # para la corrida con Wi-Fi apagado

Salida: evaluacion/resultados_<etiqueta>.csv y evaluacion/tabla_<etiqueta>.md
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

p = argparse.ArgumentParser()
p.add_argument("--archivo", default="evaluacion/casos_u5.json")
p.add_argument("--solo", nargs="*")
p.add_argument("--rep", type=int)
p.add_argument("--etiqueta", default="u5")
a = p.parse_args()

config = json.loads(Path(a.archivo).read_text(encoding="utf-8"))
reps = a.rep or config.get("repeticiones", 3)
casos = [c for c in config["casos"] if not a.solo or c["id"] in a.solo]
RE_LAT = re.compile(r"LATENCIA modelo:\s*([\d.]+)\s*s")
RE_TOTAL = re.compile(r"TIEMPO TOTAL del turno:\s*([\d.]+)\s*s")
ENTORNO = os.environ | {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}   # emojis en Windows

filas = []
for caso in casos:
    for i in range(1, reps + 1):
        cmd = [sys.executable if x == "python" else x for x in caso["comando"]]
        t0 = time.perf_counter()
        try:
            r = subprocess.run(cmd, input=caso.get("stdin", ""), capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=900, env=ENTORNO)
            salida = (r.stdout or "") + (r.stderr or "")
        except subprocess.TimeoutExpired:
            salida = "TIMEOUT"
        total = time.perf_counter() - t0
        baja = salida.lower()
        ok = all(s.lower() in baja for s in caso.get("debe_contener", [])) and \
             not any(s.lower() in baja for s in caso.get("no_debe_contener", []))
        lat = [float(x) for x in RE_LAT.findall(salida)]
        turnos = [float(x) for x in RE_TOTAL.findall(salida)]
        filas.append({"id": caso["id"], "categoria": caso["categoria"], "descripcion": caso["descripcion"],
                      "corrida": i, "paso": ok, "tiempo_total_s": round(total, 1),
                      "latencia_modelo_s": round(sum(lat), 1) if lat else "", "llamadas_modelo": len(lat),
                      "tiempo_turno_s": round(sum(turnos), 1) if turnos else ""})
        print(f"{caso['id']} corrida {i}: {'PASA' if ok else 'FALLA'} · {total:.1f} s · modelo {sum(lat):.1f} s")
        Path(f"evaluacion/salidas_{a.etiqueta}").mkdir(parents=True, exist_ok=True)
        Path(f"evaluacion/salidas_{a.etiqueta}/{caso['id']}_{i}.txt").write_text(salida, encoding="utf-8")

ruta_csv = Path(f"evaluacion/resultados_{a.etiqueta}.csv")
with ruta_csv.open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
    w.writeheader()
    w.writerows(filas)

lineas = ["| Categoría | ID | Prueba | Pasa | Repro | Tiempo medio (s) | Modelo medio (s) |", "|---|---|---|---|---|---|---|"]
for caso in casos:
    fs = [f for f in filas if f["id"] == caso["id"]]
    pasa = sum(f["paso"] for f in fs)
    t = sum(f["tiempo_total_s"] for f in fs) / len(fs)
    lm = [f["latencia_modelo_s"] for f in fs if f["latencia_modelo_s"] != ""]
    lineas.append(f"| {caso['categoria']} | {caso['id']} | {caso['descripcion']} | {pasa}/{len(fs)} | "
                  f"{'estable' if pasa in (0, len(fs)) else 'variable'} | {t:.1f} | {(sum(lm) / len(lm)) if lm else 0:.1f} |")
Path(f"evaluacion/tabla_{a.etiqueta}.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")
print("\n".join(lineas))
print(f"\nGuardado: {ruta_csv} y evaluacion/tabla_{a.etiqueta}.md")
