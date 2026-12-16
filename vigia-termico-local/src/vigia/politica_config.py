"""Política como configuración (bloqueado frente a ajustable) · Vigía Térmico local U5.

- politica.yaml tiene dos bloques: «bloqueado» y «ajustable».
- politica.lock guarda el SHA-256 del bloque «bloqueado». Si alguien cambia una clave
  bloqueada sin volver a sellar (python scripts/sellar_politica.py), el agente no arranca.
- «ajustable» solo puede QUITAR dominios de salida respecto al techo bloqueado.
- validar_herramientas() = skills validadas: solo se aceptan las herramientas registradas.
- Los correos de mantenimiento NO están aquí: viven en .env (MANTENIMIENTO_PERMITIDOS),
  fuera del repositorio.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import urlparse

import yaml

RAIZ = Path(__file__).resolve().parents[2]
RUTA_POLITICA = RAIZ / "politica.yaml"
RUTA_SELLO = RAIZ / "politica.lock"


class PoliticaInvalida(RuntimeError):
    pass


def leer_yaml(ruta: Path = RUTA_POLITICA) -> dict:
    """Lee la política SIN verificar el sello (para valores ajustables en pruebas)."""
    return yaml.safe_load(Path(ruta).read_text(encoding="utf-8"))


def huella_bloqueado(politica: dict) -> str:
    canonico = json.dumps(politica.get("bloqueado", {}), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def cargar_politica(ruta: Path = RUTA_POLITICA, sello: Path = RUTA_SELLO) -> dict:
    politica = leer_yaml(ruta)
    if not isinstance(politica, dict) or "bloqueado" not in politica or "ajustable" not in politica:
        raise PoliticaInvalida("politica.yaml debe tener los bloques 'bloqueado' y 'ajustable'")

    esperado = Path(sello).read_text(encoding="utf-8").strip() if Path(sello).exists() else None
    if esperado != huella_bloqueado(politica):
        raise PoliticaInvalida(
            "El bloque 'bloqueado' de politica.yaml no coincide con politica.lock. El agente no arranca. "
            "Si el cambio es legítimo, revísalo y vuelve a sellar con: python scripts/sellar_politica.py")

    host = urlparse(politica["bloqueado"]["modelo_base_url"]).hostname
    if host not in ("127.0.0.1", "localhost"):
        raise PoliticaInvalida(f"modelo_base_url debe apuntar a 127.0.0.1, no a {host}")

    techo = set(politica["bloqueado"].get("salida_dominios_maximos", []))
    pedidos = set(politica["ajustable"]["salida"]["dominios_permitidos"])
    if not pedidos <= techo:
        raise PoliticaInvalida(f"dominios fuera del techo bloqueado: {sorted(pedidos - techo)}")
    return politica


def validar_herramientas(nombres: list[str], politica: dict) -> None:
    registradas = set(politica["bloqueado"]["herramientas_registradas"])
    extra = set(nombres) - registradas
    if extra:
        raise PoliticaInvalida(f"Herramientas no registradas en la política: {sorted(extra)}")
    prohibidas = set(nombres) & set(politica["bloqueado"].get("herramientas_prohibidas", []))
    if prohibidas:
        raise PoliticaInvalida(f"Herramientas prohibidas presentes: {sorted(prohibidas)}")
