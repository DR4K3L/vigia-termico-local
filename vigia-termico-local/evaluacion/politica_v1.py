"""Copia de la regla 2 tal como estaba en V1 (para documentar el caso fallido).

V1 comparaba el destinatario tal cual, sensible a mayúsculas y espacios:
un correo legítimo escrito 'Mantenimiento@Example.com' se DENEGABA (falso positivo).
"""
import os


def destinatario_permitido_v1(destinatario: str) -> bool:
    permitidos = os.getenv("MANTENIMIENTO_PERMITIDOS", "mantenimiento@example.com").split(",")
    return destinatario in permitidos
