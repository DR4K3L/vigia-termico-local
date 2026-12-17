"""Parámetros desde .env y politica.yaml (nunca llaves en el código) · Vigía Térmico local U5."""
import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[2]
load_dotenv(RAIZ / ".env")

# U5: el modelo es local. La URL NO se lee del .env: vive en el bloque «bloqueado» de
# politica.yaml (sellado), para que nadie la apunte a un servidor externo sin revisión.
OVMS_MODELO = os.getenv("OVMS_MODELO", "vigia-qwen")          # --model_name de OVMS
MAX_TOKENS = int(os.getenv("VIGIA_MAX_TOKENS", "300"))
TIMEOUT_MODELO_S = int(os.getenv("VIGIA_TIMEOUT_MODELO_S", "120"))

# local = el «envío» se escribe en data/bandeja_salida.txt · mcp = Gmail real vía Zapier MCP
MODO = os.getenv("VIGIA_MODO", "local")
DB_CHECKPOINTS = os.getenv("VIGIA_DB", str(RAIZ / "data" / "checkpoints.sqlite"))
BANDEJA = Path(os.getenv("VIGIA_BANDEJA", str(RAIZ / "data" / "bandeja_salida.txt")))
DB_LOCAL = Path(os.getenv("VIGIA_DB_LOCAL", str(RAIZ / "data" / "vigia_local.sqlite")))
MAX_MENSAJES = int(os.getenv("VIGIA_MAX_MENSAJES", "8"))
RECURSION_LIMIT = int(os.getenv("VIGIA_RECURSION_LIMIT", "12"))


def requerir(nombre: str) -> str:
    valor = os.getenv(nombre)
    if not valor:
        raise RuntimeError(f"Falta {nombre} en .env (ver .env.example)")
    return valor
