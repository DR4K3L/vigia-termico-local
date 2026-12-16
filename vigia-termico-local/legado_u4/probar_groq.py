"""Prueba Groq solo (sin Gemini ni el grafo):  python probar_groq.py

1) Lista los modelos a los que TU llave tiene acceso.
2) Prueba GROQ_MODEL con texto y con herramientas.
"""
import os
import sys

sys.path.insert(0, "src")
from groq import Groq  # noqa: E402
from langchain_groq import ChatGroq  # noqa: E402

from vigia import config  # noqa: E402
from vigia.herramientas import HERRAMIENTAS  # noqa: E402

ids = sorted(m.id for m in Groq(api_key=os.getenv("GROQ_API_KEY")).models.list().data)
print("Modelos disponibles para tu llave:")
for i in ids:
    print("  -", i)
print("\nGROQ_MODEL en .env:", config.GROQ_MODEL, "→", "DISPONIBLE" if config.GROQ_MODEL in ids else "NO DISPONIBLE")
if config.GROQ_MODEL not in ids:
    sys.exit("Cambia GROQ_MODEL en .env por uno de la lista (recomendado: openai/gpt-oss-120b) y vuelve a correr.")

groq = ChatGroq(model=config.GROQ_MODEL, max_retries=0)
print("1) Texto simple:", groq.invoke("Responde solo: OK").content)
r = groq.bind_tools(HERRAMIENTAS).invoke("Busca la regla del umbral de alarma con tus herramientas.")
print("2) Con herramientas:", r.tool_calls or r.content)
