import os
import sys
import tempfile
from pathlib import Path

# U5: las pruebas nunca tocan los datos ni el log reales, ni envían correos
_TMP = Path(tempfile.mkdtemp(prefix="vigia_pruebas_"))
os.environ["VIGIA_LOG_AUDITORIA"] = str(_TMP / "auditoria.jsonl")
os.environ["VIGIA_DB_LOCAL"] = str(_TMP / "vigia_local.sqlite")
os.environ["VIGIA_DB"] = str(_TMP / "checkpoints.sqlite")
os.environ["VIGIA_BANDEJA"] = str(_TMP / "bandeja_salida.txt")
os.environ["VIGIA_MODO"] = "local"
os.environ["MANTENIMIENTO_PERMITIDOS"] = "mantenimiento@example.com"

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
