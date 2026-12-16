"""(Re)crea data/vigia_local.sqlite a partir de data/lecturas_oro_muestra.csv.

El agente la crea sola la primera vez que consulta lecturas; este script sirve para
mostrarlo en el video o para recargar los datos.  Uso:  python scripts/cargar_datos_locales.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vigia import almacen_local, config  # noqa: E402

con = almacen_local.conectar()
n = almacen_local.cargar_lecturas(con)
print(f"{n} lecturas horarias cargadas en {config.DB_LOCAL}")
for fila in con.execute("SELECT circuito, COUNT(*) n, MIN(hora) h0, MAX(hora) h1 FROM lecturas_oro GROUP BY circuito"):
    print(f"  {fila['circuito']}: {fila['n']} horas · {fila['h0']} a {fila['h1']}")
print("Órdenes registradas:", con.execute("SELECT COUNT(*) FROM ordenes").fetchone()[0])
