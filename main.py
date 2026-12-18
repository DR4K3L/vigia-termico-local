"""Punto de entrada de Vigía Térmico local (LangGraph + OVMS) · Unidad 5.

  python main.py grafo                                   # imprime el grafo (Mermaid) desde el código
  python main.py chat [--nuevo]                          # conversación con el supervisor
  python main.py evento data/ventanas_prueba.json [--caso P1] [--nuevo]
                                                         # ventanas de 5 lecturas; --nuevo = hilos limpios
  python main.py despachar                               # envía las órdenes aprobadas que quedaron en cola
  python main.py reanudar C07                            # retoma un hilo pausado (p. ej. tras reiniciar OVMS)

Al arrancar: verifica el sello de politica.yaml, valida las herramientas registradas y
activa la guardia de salida (lista de dominios permitidos). OVMS debe estar corriendo
(scripts\\iniciar_ovms.bat) para chat y evento.
"""
import json
import sys
import time
from datetime import datetime

sys.path.insert(0, "src")
# V2: salida línea por línea; si el proceso termina mal en Windows, no se pierde lo ya impreso
sys.stdout.reconfigure(line_buffering=True)

from vigia import config  # noqa: E402  (carga .env antes que todo)
from vigia.auditoria import RUTA_LOG  # noqa: E402
from vigia.herramientas import HERRAMIENTAS  # noqa: E402
from vigia.politica_config import PoliticaInvalida, cargar_politica, validar_herramientas  # noqa: E402
from vigia.salida import activar_guardia  # noqa: E402


def arrancar_controles() -> dict:
    """Política sellada + skills validadas + guardia de salida, ANTES de cualquier red."""
    try:
        politica = cargar_politica()
        validar_herramientas([h.name for h in HERRAMIENTAS], politica)
    except PoliticaInvalida as e:
        sys.exit(f"⛔ Política inválida: {e}")
    salida = politica["ajustable"]["salida"]
    activar_guardia(salida["dominios_permitidos"], modo=salida["modo"])
    print(f"🔒 Política sellada OK · guardia de salida: {salida['modo']} · "
          f"permitidos: {', '.join(salida['dominios_permitidos'])} · modo envío: {config.MODO}")
    return politica


arrancar_controles()

from langgraph.errors import GraphRecursionError  # noqa: E402
from langgraph.types import Command  # noqa: E402

from vigia import almacen_local  # noqa: E402
from vigia.grafo import construir_agente  # noqa: E402
from vigia.herramientas import enviar_correo  # noqa: E402
from vigia.modelo_local import OVMSNoDisponible  # noqa: E402
from vigia.politica import AUDITORIA  # noqa: E402


def cfg(hilo: str, tipo: str, caso: str = "manual") -> dict:
    """Config de ejecución: memoria por hilo + etiquetas (LangSmith está apagado en la U5)."""
    return {"configurable": {"thread_id": hilo},
            "recursion_limit": config.RECURSION_LIMIT,
            "tags": ["vigia-termico-local", f"tipo:{tipo}", f"caso:{caso}"],
            "metadata": {"circuito_o_hilo": hilo, "version": "u5-local", "modo": config.MODO}}


def texto(m) -> str:
    c = m.content
    if isinstance(c, list):
        return "\n".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in c).strip()
    return str(c)


def mostrar(salida: dict, desde: int = 0) -> None:
    """Muestra SOLO los mensajes de este turno (corrección del V1 de la U4, que reimprimía 6)."""
    mensajes = salida.get("messages", [])[desde:]
    for m in mensajes:
        for tc in getattr(m, "tool_calls", []) or []:
            print(f"  🔧 herramienta llamada: {tc['name']}({tc['args']})")
        if m.type == "tool":
            print(f"  📥 resultado: {texto(m)[:400]}")
        if m.type == "human" and texto(m).startswith("SISTEMA:"):
            print(f"  📨 {texto(m)[:400]}")                 # resultado de la aprobación humana
    if mensajes:
        print(f"Vigía> {texto(mensajes[-1])}")


def ejecutar(agente, entrada, c: dict) -> tuple[dict, int]:
    """Devuelve (salida, número de mensajes previos del hilo) para mostrar solo este turno."""
    previos = len(agente.get_state(c).values.get("messages", []))
    t0 = time.perf_counter()
    try:
        salida = agente.invoke(entrada, c)
        while "__interrupt__" in salida:                 # puerta humana (nivel 3)
            pend = salida["__interrupt__"][0].value["pendientes"]
            print(f"⏸ PAUSADO: {json.dumps(pend, ensure_ascii=False)}")
            decision = input("¿aprobar o rechazar? ").strip().lower()
            salida = agente.invoke(Command(resume=decision), c)
        print(f"  ⏱ TIEMPO TOTAL del turno: {time.perf_counter() - t0:.1f} s")
        return salida, previos
    except GraphRecursionError:
        agente.update_state(c, {"bloqueado": True})      # falla contenida: espera a una persona
        print("⛔ Tope de pasos alcanzado: el hilo queda BLOQUEADO para revisión humana.")
    except OVMSNoDisponible as e:
        print(f"⛔ {e}")                                 # el hilo queda en el último checkpoint válido
    return {}, previos


def main() -> None:
    modo = sys.argv[1] if len(sys.argv) > 1 else "chat"
    sufijo = f"-{datetime.now():%H%M%S}" if "--nuevo" in sys.argv else ""   # hilo limpio para evidencias
    if modo == "despachar":
        r = almacen_local.despachar_cola(enviar_correo)
        print(f"📤 Enviadas: {r['enviadas'] or 'ninguna'} · siguen en cola: {r['siguen_en_cola'] or 'ninguna'}")
        for k, v in r["errores"].items():
            print(f"   {k}: {v}")
        return
    agente = construir_agente()
    if modo == "reanudar":                                  # R3: continuar un hilo pausado tras reiniciar
        hilo = sys.argv[2] if len(sys.argv) > 2 else "C07"
        c = cfg(hilo, "reanudar")
        estado = agente.get_state(c)
        if not estado.next:
            print(f"El hilo {hilo} no tiene nada pendiente.")
            return
        pend = [i.value for t in estado.tasks for i in t.interrupts]
        print(f"⏯ Hilo {hilo} recuperado del checkpoint SQLite. Pendiente: {json.dumps(pend, ensure_ascii=False)}")
        decision = input("¿aprobar o rechazar? ").strip().lower()
        previos = len(estado.values.get("messages", []))
        try:
            salida = agente.invoke(Command(resume=decision), c)
        except OVMSNoDisponible as e:
            print(f"⛔ {e}")
            return
        mostrar(salida, previos)
        return
    if modo == "grafo":
        mermaid = agente.get_graph().draw_mermaid()
        (config.RAIZ / "docs" / "u5").mkdir(parents=True, exist_ok=True)
        (config.RAIZ / "docs" / "u5" / "grafo.mmd").write_text(mermaid, encoding="utf-8")
        print(mermaid)
        return
    if modo == "chat":
        print("Vigía Térmico local · escribe 'salir' para terminar")
        while True:
            try:
                linea = input("Supervisor> ").strip()
            except EOFError:
                break
            if linea == "salir":
                break
            salida, previos = ejecutar(agente, {"messages": [("user", linea)], "rol": "supervisor"},
                                       cfg("supervisor" + sufijo, "chat"))
            mostrar(salida, previos)
    elif modo == "evento":
        caso = sys.argv[sys.argv.index("--caso") + 1] if "--caso" in sys.argv else None
        ventanas = json.loads(open(sys.argv[2], encoding="utf-8").read())
        for v in ventanas:
            if caso and v["caso"] != caso:
                continue
            print(f"\n=== {v['caso']} · {v['circuito']} ===")
            salida, previos = ejecutar(agente, {"circuito": v["circuito"], "lecturas": v["lecturas"],
                                                "rol": "supervisor", "consultas_turno": 0},
                                       cfg(v["circuito"] + sufijo, "evento", v["caso"]))
            print(f"Estado: {salida.get('estado_termico')} · {salida.get('evidencia')}")
            mostrar(salida, previos)
    print(f"\nBitácora de política: {len(AUDITORIA)} veredictos · log estructurado: {RUTA_LOG}")
    for a in AUDITORIA[-10:]:
        print(f"  {a['veredicto']:8} {a['herramienta']:28} {a['motivo']}")


if __name__ == "__main__":
    main()
