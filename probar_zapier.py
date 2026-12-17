"""Prueba REAL del único efecto externo del agente: el correo por Gmail vía Zapier MCP (sin modelo).

  python probar_zapier.py --correo   # envía un correo de prueba al primer correo de MANTENIMIENTO_PERMITIDOS
U5: las acciones de Google Sheets ya no se usan (lecturas y órdenes están en SQLite local).
"""
import sys

sys.path.insert(0, "src")
from vigia.mcp_cliente import ServicioNoDisponible, llamar  # noqa: E402
from vigia.politica import destinatario_mantenimiento  # noqa: E402

if "--correo" not in sys.argv:
    sys.exit("Agrega --correo para enviar el correo de prueba.")
try:
    r = llamar("gmail_enviar", reintentos=1, destinatario=destinatario_mantenimiento(),
               asunto="[Vigía Térmico] Prueba de conexión", cuerpo="Correo de prueba enviado por probar_zapier.py.")
    print("OK ·", r[:700])
except ServicioNoDisponible as e:
    print("FALLÓ ·", str(e)[:900])
