# Archivos de la Unidad 4 que ya no usa la U5

Se conservan solo como referencia del historial del proyecto; no forman parte del agente local
y no se instalan sus dependencias (langchain-groq, langchain-google-genai, langsmith).

| Archivo | Por qué quedó fuera |
|---|---|
| `probar_groq.py` | Groq era el respaldo en la nube; en la U5 el modelo es local (OVMS). |
| `correr_eval_langsmith.py` | Subía trazas a LangSmith; en la U5 la evaluación es local (`evaluacion/correr_casos.py`). |
| `diagnostico_mcp.py` | Revisaba los alias de Google Sheets, que se retiraron: lecturas y órdenes están en SQLite. |
