# Vigía Térmico local · agente LangGraph con inferencia local (Unidad 5)

Agente que supervisa la temperatura de 20 circuitos de tableros eléctricos (datos **sintéticos**),
clasifica cada ventana de 5 lecturas **sin IA**, explica con un **modelo local** y redacta una orden
de inspección que **solo se envía con aprobación del supervisor** (`interrupt`).
Versión local del proyecto de la Unidad 4 (`vigia-termico-langgraph`).

**Afirmación de localidad:** local-first y offline-capable. Arquitectura híbrida: 10 de 13 componentes
corren en la máquina; solo salen el correo de una orden aprobada (Zapier MCP → Gmail) y, opcionalmente,
la consulta de clima (Open-Meteo). Ver `SOVEREIGNTY.md`.

| | U4 | U5 |
|---|---|---|
| Modelo | Gemini 3.5 Flash-Lite + Groq (nube) | **Qwen2.5-1.5B-Instruct INT4 en OVMS, 127.0.0.1:8000, CPU** |
| Lecturas y órdenes | Google Sheets vía Zapier MCP | **SQLite local** (`data/vigia_local.sqlite`) |
| Envío | Gmail vía Zapier MCP | Gmail vía Zapier MCP **solo tras aprobar**; sin red queda **en cola** |
| Trazas | LangSmith | **`logs/auditoria.jsonl`** (local) |
| Controles nuevos | — | política sellada (`politica.yaml` + `politica.lock`), skills validadas, guardia de salida |
| V2 (caso fallido) | — | en eventos el modelo solo ve las herramientas del paso; aviso con pasos explícitos; `borrador_respaldo` si el modelo no guarda el borrador |

Probado en: HP Pavilion Gaming 15-ec1024la · AMD Ryzen 7 4800H · 8 GB RAM · Windows 11.
La GTX 1650 y la Radeon integrada **no** se usan: OpenVINO solo acelera GPU/NPU de Intel. Ver `HARDWARE_PLAN.md`.

## 1. Requisitos
- Windows 11 (OVMS publica binarios para Windows 11), Python 3.12–3.14, Git.
- [Microsoft Visual C++ Redistributable x64](https://aka.ms/vs/17/release/vc_redist.x64.exe) (lo pide OVMS).
- ≈ 8 GB libres en disco. 8 GB de RAM bastan con el modelo de 1.5 B si cierras el navegador.

## 2. Instalación (en carpeta limpia)
```powershell
git clone https://github.com/<usuario>/vigia-termico-local
cd vigia-termico-local
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.lock        # o requirements.txt si aún no hay lock
pip install -r requirements-dev.txt     # perfil de máquina y SBOM (opcional)
copy .env.example .env                  # VIGIA_MODO=local no necesita ninguna llave
pytest -q                               # 42 pruebas sin modelo ni red
```

## 3. Servidor del modelo (OVMS)
```powershell
curl.exe -fL https://github.com/openvinotoolkit/model_server/releases/download/v2026.5.0/ovms_windows.zip -O
tar -xf ovms_windows.zip
.\ovms\ovms.exe --version
```
(Revisa la versión más reciente en https://github.com/openvinotoolkit/model_server/releases.)

## 4. Modelo (no está en el repositorio)
El modelo se convierte en Google Colab con `colab/convertir_modelo_colab.ipynb` (la exportación necesita
más de 8 GB de RAM). Comando usado:
```
optimum-cli export openvino --model Qwen/Qwen2.5-1.5B-Instruct --task text-generation-with-past ^
    --weight-format int4 --sym --group-size 128 --ratio 1.0 qwen2.5-1.5b-int4-ov
```
Descomprime el resultado en `models\qwen2.5-1.5b-int4-ov\` y verifica su huella:
```powershell
python scripts\manifiesto_modelo.py      # compara con MODEL_MANIFEST.json del repositorio
```
Model card: https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct (Apache 2.0).

## 5. Ejecutar
```powershell
scripts\iniciar_ovms.bat                 # terminal 1: OVMS solo en 127.0.0.1:8000, CPU
                                         # otro modelo: scripts\iniciar_ovms.bat models\qwen2.5-1.5b-int8-ov
python scripts\probar_ovms.py            # terminal 2: debe mostrar tool_calls
python main.py evento data\ventanas_prueba.json --caso P1 --nuevo
python main.py chat --nuevo
python main.py despachar                 # envía UNA vez las órdenes aprobadas que quedaron en cola sin red
python main.py grafo                     # docs/u5/grafo.mmd
```
`VIGIA_MODO=mcp` en `.env` (con `ZAPIER_MCP_URL` y `ZAPIER_MCP_TOKEN`) envía el correo real por Gmail.

## 6. Evidencia
```powershell
netstat -ano | findstr :8000                         # 127.0.0.1:8000 LISTENING (no 0.0.0.0)
python evaluacion\correr_casos.py --etiqueta int4    # tabla de pruebas, 3 corridas por caso
python evaluacion\antes_despues_salida.py            # mitigación: guardia de salida antes/después
python evaluacion\antes_despues_politica.py          # guardrail decidir() de la U4 (sigue vigente)
python scripts\perfil_maquina.py                     # perfil de la máquina
cyclonedx-py environment --output-format JSON -o sbom\sbom.cdx.json
```
Prueba sin red: activa el modo avión, ejecuta P1, aprueba → `EN_COLA`; desactiva el modo avión y
ejecuta `python main.py despachar`.

## 7. Política como configuración
- `politica.yaml` › **bloqueado**: URL del modelo (127.0.0.1), aprobación humana en nivel 3, herramientas
  registradas y prohibidas, techo de dominios de salida, sin trazas externas. Su SHA-256 está en
  `politica.lock`; si cambia sin volver a sellar, el agente **no arranca**.
- `politica.yaml` › **ajustable**: límite de lecturas por turno, dominios de salida (solo se pueden quitar),
  modo de la guardia, dispositivo y latencia objetivo.
- Para sellar un cambio revisado: `python scripts\sellar_politica.py`.
- Los correos de mantenimiento viven en `.env` (`MANTENIMIENTO_PERMITIDOS`), fuera del repositorio.

## 8. Estructura
```
main.py                    CLI: grafo | chat | evento [--caso Px] [--nuevo] | despachar
politica.yaml / .lock      política bloqueada (sellada) y ajustable
mcp_servers.json           solo el alias de Gmail (mínimo privilegio)
src/vigia/grafo.py         nodos, aristas, interrupt, checkpointer SQLite y store
src/vigia/modelo_local.py  ChatOpenAI → OVMS, latencia medida, rescate de tool calls en texto
src/vigia/herramientas.py  6 herramientas con esquema Pydantic; envío con cola sin red
src/vigia/almacen_local.py lecturas y órdenes en SQLite
src/vigia/detector.py      herramienta propia: detector determinista
src/vigia/politica.py      guardrails: decidir(), redactar(), AUDITORIA
src/vigia/politica_config.py  sello de la política y skills validadas
src/vigia/salida.py        guardia de salida (lista de dominios permitidos)
src/vigia/auditoria.py     log estructurado logs/auditoria.jsonl
src/vigia/mcp_cliente.py   Zapier MCP (solo Gmail) con reintentos
scripts/                   OVMS, perfil, datos, sello, manifiesto del modelo
evaluacion/                casos, tabla de pruebas, antes/después
tests/                     pytest sin modelo ni red (detector, política, U5, grafo simulado)
colab/                     conversión del modelo
legado_u4/                 scripts de la U4 que ya no aplican
```

## 9. Seguridad
- No se publican modelos, `.env`, llaves ni logs (`.gitignore`). Revisa antes de publicar:
  `git grep -n -i -E "api_key|token|secret"` debe mostrar solo nombres de variables.
- Ninguna herramienta corta, energiza ni toca protecciones.
- OVMS escucha solo en `127.0.0.1` (por defecto escucharía en `0.0.0.0`).
- El envío (nivel 3) pasa siempre por `interrupt()`, la lista blanca de destinatarios y la idempotencia.

## 10. Capturas
<!-- Pega aquí las mismas capturas del video (docs/u5/capturas). -->
