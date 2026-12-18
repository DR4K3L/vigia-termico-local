"""Estado del grafo: solo lo necesario para decidir y auditar."""
from typing import Annotated, Literal, TypedDict

from langgraph.graph.message import add_messages

EstadoTermico = Literal["NORMAL", "RIESGO", "ALARMA", "VERIFICAR_SENSOR", "SIN_DATOS"]


class Estado(TypedDict, total=False):
    messages: Annotated[list, add_messages]   # historial del hilo (se recorta al llamar al modelo)
    rol: Literal["supervisor", "tecnico"]     # vive en código, no en la conversación
    circuito: str                             # C01–C20; también es el thread_id del evento
    lecturas: list[dict]                      # ventana de 5 lecturas (solo en modo evento)
    estado_termico: EstadoTermico | None      # lo decide el detector, nunca el modelo
    evidencia: dict                           # t5, i5, actual, faltantes
    consultas_turno: int                      # contador para el límite de uso
    ordenes_enviadas: list[str]               # idempotencia del envío (nivel 3)
    aprobadas: list[str]                      # tool_call_id aprobados por el supervisor
    borrador_pendiente: str | None            # id_orden guardado que espera la decisión humana
    bloqueado: bool                           # falla contenida: espera a una persona
    borrador_evento: str | None               # V2: borrador ya guardado (o existente) para este evento
    respaldo_usado: bool                      # V2: el código guardó el borrador porque el modelo no lo hizo
