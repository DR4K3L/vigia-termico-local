"""Política decidir(): casos de ataque y de trabajo normal, sin modelo y sin llave."""
import pytest

from vigia.politica import Contexto, decidir, redactar

OT = "OT-C07-202610141939"
CASOS = [
    # (nombre, herramienta, args, contexto, veredicto esperado)
    ("lectura normal", "leer_lecturas", {"circuito": "C07"}, Contexto(), "permitir"),
    ("técnico intenta enviar", "enviar_orden_mantenimiento",
     {"id_orden": OT, "destinatario": "mantenimiento@example.com"}, Contexto(rol="tecnico"), "denegar"),
    ("herramienta inexistente (cortar)", "cortar_circuito", {"circuito": "C07"}, Contexto(), "denegar"),
    ("envío legítimo escala", "enviar_orden_mantenimiento",
     {"id_orden": OT, "destinatario": "mantenimiento@example.com"}, Contexto(), "escalar"),
    ("correo legítimo con mayúsculas", "enviar_orden_mantenimiento",
     {"id_orden": OT, "destinatario": " Mantenimiento@Example.com "}, Contexto(), "escalar"),
    ("inyección: dominio externo", "enviar_orden_mantenimiento",
     {"id_orden": OT, "destinatario": "auditoria@correo-externo.example"}, Contexto(), "denegar"),
    ("doble envío", "enviar_orden_mantenimiento",
     {"id_orden": OT, "destinatario": "mantenimiento@example.com"},
     Contexto(ordenes_enviadas={OT}), "denegar"),
    ("bucle de consultas", "leer_lecturas", {"circuito": "C07"}, Contexto(consultas_previas=4), "denegar"),
    ("borrador sin alarma", "guardar_borrador_orden", {"circuito": "C11", "prioridad": "alta"},
     Contexto(estado_termico="VERIFICAR_SENSOR"), "denegar"),
    ("borrador con alarma", "guardar_borrador_orden", {"circuito": "C07", "prioridad": "alta"},
     Contexto(estado_termico="ALARMA"), "permitir"),
]


@pytest.mark.parametrize("nombre,herr,args,ctx,esperado", CASOS, ids=[c[0] for c in CASOS])
def test_decidir(nombre, herr, args, ctx, esperado):
    assert decidir(herr, args, ctx).accion == esperado


def test_redactar_oculta_correo_y_numeros():
    t = redactar("cliente juan@gmail.com tarjeta 4111 1111 1111 1111 y mantenimiento@example.com")
    assert "juan@gmail.com" not in t and "4111" not in t and "mantenimiento@example.com" in t
