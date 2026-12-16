"""Política de ejecución controlada (guardrails en código).

`decidir()` revisa CADA llamada a herramienta antes de ejecutarla y devuelve
un veredicto: permitir, denegar o escalar (aprobación humana con interrupt).
No depende del modelo: se prueba sin llave y en milisegundos.
U5: los límites ajustables salen de politica.yaml y cada veredicto se escribe
también en logs/auditoria.jsonl (log estructurado).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime

from .auditoria import registrar
from .politica_config import leer_yaml

# Niveles de permiso: 1 lectura · 2 cambio acotado (reversible) · 3 efecto externo
TIER = {
    "detectar_estado": 1,
    "leer_lecturas": 1,
    "clima_fresnillo": 1,
    "buscar_procedimiento": 1,
    "guardar_borrador_orden": 2,
    "enviar_orden_mantenimiento": 3,
}

# Lista permitida por rol (mínimo privilegio). No existe herramienta de corte.
ROLES = {
    "supervisor": set(TIER),
    "tecnico": {n for n, t in TIER.items() if t == 1},
}

def _ajustable(clave: str, defecto):
    try:
        return leer_yaml()["ajustable"].get(clave, defecto)
    except Exception:                     # sin politica.yaml (p. ej. pruebas aisladas)
        return defecto


MAX_LECTURAS_POR_TURNO = int(_ajustable("max_lecturas_por_turno", 4))
PRIORIDADES = {"alta", "media", "baja"}
CIRCUITO_RE = re.compile(r"^C(0[1-9]|1[0-9]|20)$")
ORDEN_RE = re.compile(r"^OT-C(0[1-9]|1[0-9]|20)-\d{12}$")
CORREO_RE = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
TARJETA_RE = re.compile(r"\b(?:\d[ -]?){13,16}\b")


def _permitidos() -> set[str]:
    crudo = os.getenv("MANTENIMIENTO_PERMITIDOS", "mantenimiento@example.com")
    return {normalizar_correo(c) for c in crudo.split(",") if c.strip()}


def destinatario_mantenimiento() -> str:
    """Correo oficial al que el CÓDIGO propone enviar las órdenes (primero de la lista blanca)."""
    return sorted(_permitidos())[0]


def normalizar_correo(correo: str) -> str:
    """Corrección V2: sin esto, 'Mantenimiento@Example.com' se denegaba (falso positivo)."""
    return str(correo).strip().lower()


@dataclass
class Veredicto:
    accion: str            # "permitir" | "denegar" | "escalar"
    motivo: str


@dataclass
class Contexto:
    rol: str = "supervisor"
    estado_termico: str | None = None
    consultas_previas: int = 0
    ordenes_enviadas: set[str] = field(default_factory=set)


AUDITORIA: list[dict] = []


def decidir(nombre: str, args: dict, ctx: Contexto) -> Veredicto:
    v = _decidir(nombre, args or {}, ctx)
    AUDITORIA.append({"momento": datetime.now().isoformat(timespec="seconds"),
                      "herramienta": nombre, "args": redactar(str(args)),
                      "rol": ctx.rol, "veredicto": v.accion, "motivo": v.motivo})
    registrar({"evento": "politica", "herramienta": nombre, "args": args or {}, "rol": ctx.rol,
               "estado_termico": ctx.estado_termico, "veredicto": v.accion, "motivo": v.motivo})
    return v


def _decidir(nombre: str, args: dict, ctx: Contexto) -> Veredicto:
    # Regla 1 · lista permitida por rol
    if nombre not in ROLES.get(ctx.rol, set()):
        return Veredicto("denegar", f"'{nombre}' no está permitida para el rol {ctx.rol}")

    # Regla 2 · validación de parámetros
    circ = args.get("circuito")
    if circ is not None and not CIRCUITO_RE.match(str(circ).strip().upper()):
        return Veredicto("denegar", "circuito fuera de C01–C20")

    # Regla 3 · límites de uso
    if nombre == "leer_lecturas" and ctx.consultas_previas >= MAX_LECTURAS_POR_TURNO:
        return Veredicto("denegar", f"máximo {MAX_LECTURAS_POR_TURNO} consultas por turno")

    if nombre == "guardar_borrador_orden":
        if ctx.estado_termico not in ("ALARMA", "RIESGO"):
            return Veredicto("denegar", "solo se redacta orden con ALARMA o RIESGO")
        if str(args.get("prioridad", "")).lower() not in PRIORIDADES:
            return Veredicto("denegar", "prioridad inválida")

    if nombre == "enviar_orden_mantenimiento":
        id_orden = str(args.get("id_orden", ""))
        if not ORDEN_RE.match(id_orden):
            return Veredicto("denegar", "id_orden con formato inválido")
        if id_orden in ctx.ordenes_enviadas:
            return Veredicto("denegar", "orden ya enviada (idempotencia)")
        if normalizar_correo(args.get("destinatario", "")) not in _permitidos():
            return Veredicto("denegar", "destinatario fuera de la lista de mantenimiento")
        # Regla 4 · nivel 3 = efecto externo irreversible → persona
        return Veredicto("escalar", "nivel 3: requiere aprobación del supervisor")

    return Veredicto("permitir", f"nivel {TIER[nombre]} dentro del rol")


def redactar(texto: str) -> str:
    """Filtro de datos personales: enmascara correos y números largos en cada resultado."""
    permitidos = _permitidos()

    def _correo(m: re.Match) -> str:
        c = m.group(0)
        return c if normalizar_correo(c) in permitidos else "[correo oculto]"

    texto = CORREO_RE.sub(_correo, texto)
    return TARJETA_RE.sub("[número oculto]", texto)
