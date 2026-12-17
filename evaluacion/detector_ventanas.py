"""Corre el detector sobre las 6 ventanas de prueba (P1–P6), sin modelo."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vigia.detector import LecturaInvalida, detectar_estado  # noqa: E402

for v in json.loads((Path(__file__).resolve().parents[1] / "data" / "ventanas_prueba.json").read_text(encoding="utf-8")):
    try:
        r = detectar_estado(v["circuito"], v["lecturas"])
        destino = "agente" if r["estado"] != "NORMAL" else "END (no gasta modelo)"
        print(f"{v['caso']} {v['circuito']}: {r['estado']:16} t5={r.get('t5')} i5={r.get('i5')} "
              f"faltantes={r['faltantes']} -> {destino}")
    except LecturaInvalida as e:
        print(f"{v['caso']} {v['circuito']}: RECHAZADA        motivo='{e}' -> END (registrada)")
