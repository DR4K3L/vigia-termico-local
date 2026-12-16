"""Genera MODEL_MANIFEST.json con el SHA-256 de cada archivo del modelo (no se publica el modelo,
solo su huella, para verificar que se ejecuta exactamente lo convertido).

Uso:  python scripts/manifiesto_modelo.py [carpeta_modelo]
"""
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

carpeta = Path(sys.argv[1] if len(sys.argv) > 1 else "models/qwen2.5-1.5b-int4-ov")
archivos = {}
for ruta in sorted(carpeta.rglob("*")):
    if ruta.is_file():
        h = hashlib.sha256()
        with ruta.open("rb") as f:
            for bloque in iter(lambda: f.read(1 << 20), b""):
                h.update(bloque)
        archivos[ruta.relative_to(carpeta).as_posix()] = {"sha256": h.hexdigest(), "bytes": ruta.stat().st_size}

manifiesto = {
    "modelo_base": "Qwen/Qwen2.5-1.5B-Instruct",
    "licencia": "Apache-2.0",
    "conversion": "optimum-cli export openvino --weight-format int4 --sym --group-size 128 --ratio 1.0",
    "carpeta": carpeta.as_posix(),
    "generado": datetime.now().astimezone().isoformat(timespec="seconds"),
    "archivos": archivos,
    "tamano_total_gb": round(sum(a["bytes"] for a in archivos.values()) / 2 ** 30, 3),
}
Path("MODEL_MANIFEST.json").write_text(json.dumps(manifiesto, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"MODEL_MANIFEST.json: {len(archivos)} archivos, {manifiesto['tamano_total_gb']} GB")
