"""Calcula el SHA-256 del bloque «bloqueado» de politica.yaml y lo guarda en politica.lock.

Uso:  python scripts/sellar_politica.py
Ejecútalo solo después de revisar un cambio legítimo en el bloque bloqueado.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vigia.politica_config import RUTA_POLITICA, RUTA_SELLO, huella_bloqueado, leer_yaml  # noqa: E402

politica = leer_yaml()
techo = set(politica["bloqueado"].get("salida_dominios_maximos", []))
pedidos = set(politica["ajustable"]["salida"]["dominios_permitidos"])
if not pedidos <= techo:
    sys.exit(f"ajustable.salida.dominios_permitidos agrega dominios fuera del techo: {sorted(pedidos - techo)}")
huella = huella_bloqueado(politica)
RUTA_SELLO.write_text(huella + "\n", encoding="utf-8")
print(f"{RUTA_SELLO.name} = {huella}  (bloque «bloqueado» de {RUTA_POLITICA.name})")
