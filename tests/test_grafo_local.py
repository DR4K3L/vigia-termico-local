"""Recorrido completo del grafo con un modelo simulado (sin OVMS y sin red).

Comprueba que, al cambiar Gemini por el modelo local, el flujo de la U4 sigue intacto:
detector → agente → herramientas → aprobar_envio (interrupt) → envío / cola.
"""
import json
from pathlib import Path

import pytest

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from vigia import almacen_local, salida
from vigia.grafo import construir_agente

V = {v["caso"]: v for v in json.loads(
    (Path(__file__).resolve().parents[1] / "data" / "ventanas_prueba.json").read_text(encoding="utf-8"))}


@pytest.fixture(autouse=True)
def base_limpia(tmp_path, monkeypatch):
    """Cada prueba con su propia SQLite: el id OT-Cxx-AAAAMMDDhhmm se repite dentro del mismo minuto."""
    from vigia import config
    monkeypatch.setattr(config, "DB_LOCAL", tmp_path / "vigia_local.sqlite")


def modelo_guion(respuestas):
    """Devuelve las respuestas en orden, como lo haría el modelo local con temperature=0."""
    pila = list(respuestas)
    return RunnableLambda(lambda _mensajes: pila.pop(0))


def _p1(agente, hilo):
    c = {"configurable": {"thread_id": hilo}, "recursion_limit": 12}
    s = agente.invoke({"circuito": "C07", "lecturas": V["P1"]["lecturas"], "rol": "supervisor",
                       "consultas_turno": 0}, c)
    return s, c


def _guion_alarma():
    return modelo_guion([
        AIMessage("", tool_calls=[
            {"name": "buscar_procedimiento", "args": {"tema": "umbral"}, "id": "t1"},
            {"name": "guardar_borrador_orden", "args": {"circuito": "C07", "prioridad": "alta",
                                                        "resumen": "C07 en ALARMA: t5 70.33 °C (K01). Inspección."},
             "id": "t2"}]),
        AIMessage("C07 en ALARMA (K01). Orden aprobada.\nID_ORDEN: OT-C07"),
    ])


def test_p1_alarma_pausa_y_envio_local():
    agente = construir_agente(modelo=_guion_alarma(), checkpointer=MemorySaver())
    s, c = _p1(agente, "C07-a")
    assert s["estado_termico"] == "ALARMA" and "__interrupt__" in s
    id_orden = s["__interrupt__"][0].value["pendientes"][0]["id"]
    assert almacen_local.estado_orden(id_orden) == "pendiente_aprobacion"
    s = agente.invoke(Command(resume="aprobar"), c)
    assert almacen_local.estado_orden(id_orden) == "enviada"          # VIGIA_MODO=local → bandeja
    assert id_orden in s["ordenes_enviadas"]


def test_p1_sin_red_queda_en_cola(monkeypatch):
    import vigia.herramientas as h

    def sin_red(_orden):
        raise ConnectionError("sin red")
    monkeypatch.setattr(h, "enviar_correo", sin_red)
    agente = construir_agente(modelo=_guion_alarma(), checkpointer=MemorySaver())
    s, c = _p1(agente, "C07-b")
    id_orden = s["__interrupt__"][0].value["pendientes"][0]["id"]
    s = agente.invoke(Command(resume="aprobar"), c)
    assert almacen_local.estado_orden(id_orden) == "en_cola"
    assert any("EN_COLA" in str(m.content) for m in s["messages"])


def test_p2_normal_no_llama_al_modelo():
    def no_me_llames(_):
        raise AssertionError("NORMAL no debe llamar al modelo")
    agente = construir_agente(modelo=RunnableLambda(no_me_llames), checkpointer=MemorySaver())
    s = agente.invoke({"circuito": "C03", "lecturas": V["P2"]["lecturas"], "rol": "supervisor"},
                      {"configurable": {"thread_id": "C03"}})
    assert s["estado_termico"] == "NORMAL"


def test_guardia_activa_con_el_grafo():
    """Con la guardia activa, el clima a un dominio no permitido no rompe el grafo."""
    salida.activar_guardia(["mcp.zapier.com"], modo="bloquear")      # Open-Meteo fuera de la lista
    try:
        from vigia.herramientas import clima_fresnillo
        assert clima_fresnillo.invoke({}).startswith("SIN_RED")
    finally:
        salida.desactivar_guardia()


def test_borrador_repetido_no_vuelve_a_pedir_aprobacion():
    """Mismo circuito y mismo minuto en otro hilo: el borrador ya existe y no se propone otro envío."""
    agente = construir_agente(modelo=_guion_alarma(), checkpointer=MemorySaver())
    s, c = _p1(agente, "C07-c")
    agente.invoke(Command(resume="aprobar"), c)
    agente2 = construir_agente(modelo=_guion_alarma(), checkpointer=MemorySaver())
    s2, _ = _p1(agente2, "C07-d")
    assert "__interrupt__" not in s2


# --------------------- V2: caso fallido real de la U5 ---------------------
def _llamada_detectar_v1():
    """Lo que hizo Qwen2.5-1.5B INT4 en la corrida V1: detectar_estado con 1 lectura inventada."""
    return AIMessage("", tool_calls=[{"name": "detectar_estado", "id": "v1", "args": {
        "circuito": "C07", "lecturas": [{"temperature_C": 70.33, "current_A": 90.82, "load_pct": 79.69,
                                         "max_current": 92.1, "missing_values": 0}]}}])


def test_v2_respaldo_cuando_el_modelo_no_guarda_borrador():
    modelo = modelo_guion([_llamada_detectar_v1(),
                           AIMessage("Lo siento por la confusión, inténtalo nuevamente."),
                           AIMessage("C07 en ALARMA; orden aprobada.\nID_ORDEN: OT-C07")])
    agente = construir_agente(modelo=modelo, checkpointer=MemorySaver())
    s, c = _p1(agente, "C07-v2")
    textos = [str(m.content) for m in s["messages"]]
    assert any("HERRAMIENTA_NO_DISPONIBLE" in t for t in textos)       # detectar_estado ya no se ejecuta
    assert any("BORRADOR_RESPALDO" in t for t in textos)               # el código guardó el borrador
    assert "__interrupt__" in s                                         # y la puerta humana sigue ahí
    id_orden = s["__interrupt__"][0].value["pendientes"][0]["id"]
    s = agente.invoke(Command(resume="aprobar"), c)
    assert almacen_local.estado_orden(id_orden) == "enviada" and s["respaldo_usado"]


def test_v2_sin_respaldo_si_el_modelo_si_guarda():
    agente = construir_agente(modelo=_guion_alarma(), checkpointer=MemorySaver())
    s, c = _p1(agente, "C07-v2b")
    assert not any("BORRADOR_RESPALDO" in str(m.content) for m in s["messages"])
    assert "__interrupt__" in s


def test_v2_verificar_sensor_no_genera_borrador():
    modelo = modelo_guion([_llamada_detectar_v1(), AIMessage("Revisar sensor del C11.\nID_ORDEN: ninguna")])
    agente = construir_agente(modelo=modelo, checkpointer=MemorySaver())
    s = agente.invoke({"circuito": "C11", "lecturas": V["P5"]["lecturas"], "rol": "supervisor"},
                      {"configurable": {"thread_id": "C11-v2"}})
    assert s["estado_termico"] == "VERIFICAR_SENSOR" and "__interrupt__" not in s
    assert not any("BORRADOR" in str(m.content) for m in s["messages"])


def test_v2_aviso_evento_trae_pasos_explicitos():
    from vigia.grafo import aviso_evento
    texto = aviso_evento("C07", {"estado": "ALARMA", "t5": 70.33, "i5": 90.82, "actual": 79.69, "faltantes": 0})
    assert 'tema="umbral"' in texto and 'circuito="C07"' in texto and "no lo repitas" in texto
