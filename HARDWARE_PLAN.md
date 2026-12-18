# HARDWARE_PLAN · Vigía Térmico local

> Valores medidos el 17–18 dic 2026 (perfil_maquina.py, Colab, Administrador de tareas y logs/auditoria.jsonl). Lo que sigue entre `< >` falta medir.

## Máquina
| Recurso | Valor | Uso |
|---|---|---|
| Equipo | HP Pavilion Gaming 15-ec1024la | — |
| CPU | AMD Ryzen 7 4800H, 8 núcleos / 16 hilos, Zen 2 (AVX2, sin AVX-512) | **Dispositivo de inferencia** |
| RAM | 8 GB DDR4-3200, un módulo (canal sencillo); Windows deja 7.4 GB utilizables · libre: 3.2 GB en reposo, 1.0 GB con VS Code | Recurso más justo |
| GPU | NVIDIA GTX 1650 4 GB + Radeon integrada | **No se usan**. OpenVINO 2026.5.1 lista la GTX 1650 como `GPU` (OpenCL), pero Intel solo valida sus GPU |
| NPU | No tiene | — |
| SO | Windows 11 (build 10.0.26300) · OpenVINO 2026.5.1 | OVMS publica binarios para Windows 11 |

## Modelo
- Base: `Qwen/Qwen2.5-1.5B-Instruct` (Apache 2.0), revisión `<hash del commit en HF: pestaña Files › History>`.
- Compresión: OpenVINO IR, pesos INT4 simétricos, group-size 128, ratio 1.0 (NNCF vía `optimum-cli`).
- Conversión en Google Colab: la exportación carga el modelo completo y 8 GB no alcanzan con holgura.
- Tamaño: BF16 2.9 GB → INT8 1.5 GB → INT4 889 MB. Comparación: 3B BF16 5.8 GB → INT4 1.7 GB (solo hipótesis).
- NNCF: 1.5B INT8 197/197 capas int8_asym; 3B INT4 252/254 capas int4_sym g128 + 1 int8.
- SHA-256 de los zip de Colab: INT4 `6705c9625b210ea3486e722904838ee97e790c86340cb051ee80e1d5b96bcb36` · INT8 `8ae69a46290e7b3ebeefbef531b0026f19f0de703e69ce4dee564524ac778919`.

## Runtime y dispositivo
- OVMS `<versión: .\ovms\ovms.exe --version>`, REST en `127.0.0.1:8000` (`--rest_bind_address 127.0.0.1`), API compatible con OpenAI en `/v3`.
- `--task text_generation --target_device CPU --tool_parser hermes3 --cache_size 1`.
- Por qué OVMS y no OpenVINO GenAI incrustado: OVMS ya interpreta las llamadas a herramientas y el grafo
  solo cambia el constructor del modelo. Costo: un puerto abierto (enlazado a 127.0.0.1).
- Plan B si el equipo tiene Windows 10: OpenVINO GenAI incrustado.

## Memoria
| Concepto | Estimado |
|---|---|
| Pesos INT4 (1.54 B × ~0.5 B) | ≈ 1.0 GB |
| Caché KV (2 × 28 capas × 2 cabezas KV × 128 × 2 B ≈ 28 KB/token) | ≈ 0.12 GB a 4,096 tokens; reserva 1 GB |
| OVMS | ≈ 0.5 GB |
| Agente (Python, LangGraph, SQLite) | ≈ 0.4 GB |
| **Proyecto** | **≈ 3 GB** |
| Windows + Administrador de tareas + OBS en reposo (medido) | 6.1 GB |
| **Pico total medido** | **6.7 de 7.4 GB utilizables (91 %)** con VS Code abierto |

Regla: si la memoria supera 90 %, cerrar aplicaciones; nunca usar el 3B como modelo principal.

## Plan en la nube (si no cupiera)
OVMS en una VM con Intel Xeon (p. ej. Intel Tiber AI Cloud), túnel cifrado y guardia de salida solo hacia
ese host. La afirmación pasaría a «híbrido» y se perdería el modo offline de T2.
Alternativa local: ampliar a 16 GB (HP indica hasta 32 GB DDR4-3200), que además activa doble canal.

## Latencia (limitación documentada)
CPU (154 llamadas del log): ≈ 13.5 tok/s en caliente · P1 ≈ 5.8 s + 2.6 s de modelo (≈ 8.4 s) · primera llamada tras arrancar OVMS 15–25 s · turno en frío 21.6–29.1 s · primer token no medido (sin streaming) · objetivo < 30 s ✓.
Medida con cargador conectado y modo de energía «Mejor rendimiento».
