"""Guardia de salida (lista de dominios permitidos) · Vigía Térmico local U5.

activar_guardia() reemplaza socket.getaddrinfo de Python. Cualquier biblioteca
que abra una conexión por nombre (httpx, requests, cliente MCP, LangSmith)
tiene que resolver el host primero, así que pasa por aquí.

Modos:
  - "bloquear" (V2): niega todo host fuera de la lista y lo registra.
  - "observar" (V1, solo para la medición antes/después): registra pero deja pasar.

Proxies: si hubiera un proxy HTTP configurado, las bibliotecas resolverían el nombre del
PROXY y no el del destino, y la guardia no vería el destino real. Por eso activar_guardia()
desactiva los proxies para este proceso (NO_PROXY=*) y lo registra.

Limitación declarada: un proceso aparte o una extensión en C que resuelva
nombres por su cuenta no pasa por esta guardia (no es un firewall del SO).
"""
from __future__ import annotations

import ipaddress
import os
import socket
from typing import Iterable

from .auditoria import registrar

_GETADDRINFO_ORIGINAL = socket.getaddrinfo
HOSTS_LOCALES = {"localhost", "127.0.0.1", "::1"}


class EgresoDenegado(ConnectionError):
    """Se lanza cuando el host no está en la lista de dominios permitidos."""


_estado = {"activa": False, "modo": "bloquear", "permitidos": set(), "entorno_previo": {}}
_VARIABLES_PROXY = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy",
                    "NO_PROXY", "no_proxy")


def _normalizar(host) -> str:
    if isinstance(host, bytes):
        host = host.decode("ascii", "ignore")
    return str(host or "").strip().rstrip(".").lower()


def _es_local(host: str) -> bool:
    if host in HOSTS_LOCALES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _permitido(host: str) -> bool:
    for dominio in _estado["permitidos"]:
        if host == dominio or host.endswith("." + dominio):
            return True
    return False


def _guardia(host, *args, **kwargs):
    h = _normalizar(host)
    if _es_local(h):
        return _GETADDRINFO_ORIGINAL(host, *args, **kwargs)

    permitido = _permitido(h)
    if not permitido and _estado["modo"] == "bloquear":
        registrar({"evento": "salida", "host": h, "veredicto": "denegar", "motivo": "fuera de lista"})
        raise EgresoDenegado(f"EGRESO_DENEGADO: {h} no está en la lista de dominios permitidos")

    veredicto = "permitir" if permitido else "observado_fuera_de_lista"
    try:
        resultado = _GETADDRINFO_ORIGINAL(host, *args, **kwargs)
    except socket.gaierror:
        registrar({"evento": "salida", "host": h, "veredicto": "sin_red" if permitido else veredicto})
        raise
    registrar({"evento": "salida", "host": h, "veredicto": veredicto})
    return resultado


def activar_guardia(dominios_permitidos: Iterable[str], modo: str = "bloquear") -> None:
    if modo not in ("bloquear", "observar"):
        raise ValueError("modo debe ser 'bloquear' u 'observar'")
    if not _estado["activa"]:
        _estado["entorno_previo"] = {k: os.environ.get(k) for k in _VARIABLES_PROXY}
    habia_proxy = any(os.environ.get(k) for k in _VARIABLES_PROXY[:6])
    for k in _VARIABLES_PROXY[:6]:
        os.environ.pop(k, None)
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "*"      # también ignora el proxy del registro de Windows
    _estado.update(activa=True, modo=modo, permitidos={_normalizar(d) for d in dominios_permitidos})
    socket.getaddrinfo = _guardia
    registrar({"evento": "guardia", "modo": modo, "permitidos": sorted(_estado["permitidos"]),
               "proxy_desactivado": habia_proxy})


def desactivar_guardia() -> None:
    socket.getaddrinfo = _GETADDRINFO_ORIGINAL
    for k, v in _estado.get("entorno_previo", {}).items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    _estado["activa"] = False


def hay_red(host: str = "api.open-meteo.com", timeout: float = 3.0) -> bool:
    """True si el host resuelve y acepta conexión en 443 (respeta la guardia)."""
    try:
        with socket.create_connection((host, 443), timeout=timeout):
            return True
    except (OSError, EgresoDenegado):
        return False
