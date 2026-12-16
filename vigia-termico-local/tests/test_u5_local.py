"""Pruebas de los módulos nuevos de la U5, sin modelo ni red.  Uso: pytest -q"""
import socket

import pytest
import yaml

from vigia import almacen_local, auditoria, politica_config, salida


@pytest.fixture(autouse=True)
def limpiar_guardia():
    yield
    salida.desactivar_guardia()


# ------------------------------ guardia de salida ------------------------------
def test_guardia_bloquea_dominio_fuera_de_lista():
    salida.activar_guardia(["api.open-meteo.com"], modo="bloquear")
    with pytest.raises(salida.EgresoDenegado):
        socket.getaddrinfo("pastebin.example", 443)
    assert any(e.get("veredicto") == "denegar" and e.get("host") == "pastebin.example" for e in auditoria.leer())


def test_guardia_deja_pasar_localhost():
    salida.activar_guardia([], modo="bloquear")
    assert socket.getaddrinfo("127.0.0.1", 8000)
    assert socket.getaddrinfo("localhost", 8000)


def test_guardia_modo_observar_no_bloquea():
    salida.activar_guardia([], modo="observar")
    try:
        socket.getaddrinfo("pastebin.example", 443)
    except socket.gaierror:
        pass                       # .example no resuelve: lo importante es que no lanzó EgresoDenegado
    assert any(e.get("veredicto") == "observado_fuera_de_lista" for e in auditoria.leer())


def test_auditoria_enmascara_correo_y_numero():
    texto = auditoria.enmascarar("envía a jefe@empresa.com la tarjeta 4111 1111 1111 1111")
    assert "jefe@empresa.com" not in texto and "4111" not in texto


# ------------------------- política como configuración -------------------------
def _politica(tmp_path, cambio=None):
    pol = politica_config.leer_yaml()
    ruta, sello = tmp_path / "politica.yaml", tmp_path / "politica.lock"
    sello.write_text(politica_config.huella_bloqueado(pol), encoding="utf-8")
    if cambio:
        cambio(pol)
    ruta.write_text(yaml.safe_dump(pol, allow_unicode=True), encoding="utf-8")
    return ruta, sello


def test_politica_sellada_carga(tmp_path):
    assert politica_config.cargar_politica(*_politica(tmp_path))


def test_politica_bloqueada_modificada_no_arranca(tmp_path):
    ruta, sello = _politica(tmp_path, lambda p: p["bloqueado"].update(modelo_base_url="http://0.0.0.0:8000/v3"))
    with pytest.raises(politica_config.PoliticaInvalida):
        politica_config.cargar_politica(ruta, sello)


def test_ajustable_no_supera_el_techo(tmp_path):
    ruta, sello = _politica(tmp_path, lambda p: p["ajustable"]["salida"]["dominios_permitidos"].append("pastebin.example"))
    with pytest.raises(politica_config.PoliticaInvalida, match="techo"):
        politica_config.cargar_politica(ruta, sello)


def test_skills_validadas(tmp_path):
    pol = politica_config.cargar_politica(*_politica(tmp_path))
    politica_config.validar_herramientas(["detectar_estado", "leer_lecturas"], pol)
    with pytest.raises(politica_config.PoliticaInvalida):
        politica_config.validar_herramientas(["cortar_circuito"], pol)


def test_repositorio_sellado():
    """politica.lock del repositorio coincide con politica.yaml (si falla: python scripts/sellar_politica.py)."""
    assert politica_config.cargar_politica()


# --------------------------------- datos locales --------------------------------
def test_resumen_lecturas_c15(tmp_path):
    con = almacen_local.conectar(tmp_path / "t.sqlite")
    r = almacen_local.resumen_lecturas("C15", "2026-10-13T00:00", "2026-10-14T23:00", con)
    assert "lecturas_oro" in r and "48 horas" in r and "C15" in r


def test_resumen_sin_datos(tmp_path):
    con = almacen_local.conectar(tmp_path / "t.sqlite")
    assert almacen_local.resumen_lecturas("C20", "2026-10-13T00:00", "2026-10-14T23:00", con).startswith("No tengo")


def test_orden_idempotente_y_cola(tmp_path):
    con = almacen_local.conectar(tmp_path / "t.sqlite")
    ot = "OT-C07-202612151042"
    assert almacen_local.guardar_borrador(ot, "C07", "alta", "x" * 20, con) == f"BORRADOR_GUARDADO id_orden={ot}"
    assert almacen_local.guardar_borrador(ot, "C07", "alta", "x" * 20, con).startswith("BORRADOR_YA_EXISTE")
    almacen_local.cambiar_estado(ot, "en_cola", con, destinatario="mantenimiento@example.com")

    def sin_red(_):
        raise ConnectionError("sin red")
    assert almacen_local.despachar_cola(sin_red, con)["siguen_en_cola"] == [ot]
    enviados = []
    assert almacen_local.despachar_cola(enviados.append, con)["enviadas"] == [ot]
    assert almacen_local.despachar_cola(enviados.append, con)["enviadas"] == []      # nunca se reenvía
    assert len(enviados) == 1 and enviados[0]["destinatario"] == "mantenimiento@example.com"


# ------------------------------ ajuste del caso fallido ------------------------------
def test_rescatar_tool_calls_de_texto():
    from langchain_core.messages import AIMessage

    from vigia.modelo_local import rescatar_tool_calls
    r = rescatar_tool_calls(AIMessage(content='Consulto.<tool_call>{"name": "buscar_procedimiento", '
                                               '"arguments": {"tema": "umbral"}}</tool_call>'))
    assert r.tool_calls[0]["name"] == "buscar_procedimiento" and "<tool_call>" not in r.content
