# HARDWARE_PLAN · Vigía Térmico local

> Los valores entre `< >` se llenan con tus mediciones (perfil_maquina.py, Colab, Administrador de tareas).

## Máquina
| Recurso | Valor | Uso |
|---|---|---|
| Equipo | HP Pavilion Gaming 15-ec1024la | — |
| CPU | AMD Ryzen 7 4800H, 8 núcleos / 16 hilos, Zen 2 (AVX2, sin AVX-512) | **Dispositivo de inferencia** |
| RAM | 8 GB DDR4-3200, un módulo (canal sencillo) · libre en reposo: `<x> GB` | Recurso más justo |
| GPU | NVIDIA GTX 1650 4 GB + Radeon integrada | **No se usan**: OpenVINO solo acelera GPU/NPU de Intel |
| NPU | No tiene | — |
| SO | `<Windows 11 versión>` | OVMS publica binarios para Windows 11 |

## Modelo
- Base: `Qwen/Qwen2.5-1.5B-Instruct` (Apache 2.0), revisión `<hash del commit en HF>`.
- Compresión: OpenVINO IR, pesos INT4 simétricos, group-size 128, ratio 1.0 (NNCF vía `optimum-cli`).
- Conversión en Google Colab: la exportación carga el modelo completo y 8 GB no alcanzan con holgura.
- Tamaño: BF16 `<x> GB` → INT8 `<x> GB` → INT4 `<x> GB`. Comparación: 3B INT4 `<x> GB` (solo hipótesis).

## Runtime y dispositivo
- OVMS `<versión>`, REST en `127.0.0.1:8000` (`--rest_bind_address 127.0.0.1`), API compatible con OpenAI en `/v3`.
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
| Windows en reposo (medido) | `<x> GB` |
| **Pico total medido** | `<x> GB de 8 GB` |

Regla: si la memoria supera 90 %, cerrar aplicaciones; nunca usar el 3B como modelo principal.

## Plan en la nube (si no cupiera)
OVMS en una VM con Intel Xeon (p. ej. Intel Tiber AI Cloud), túnel cifrado y guardia de salida solo hacia
ese host. La afirmación pasaría a «híbrido» y se perdería el modo offline de T2.
Alternativa local: ampliar a 16 GB (HP indica hasta 32 GB DDR4-3200), que además activa doble canal.

## Latencia (limitación documentada)
CPU: `<x> s` por turno · `<x> tok/s` · primer token `<x> s` · objetivo < 30 s.
Medida con cargador conectado y modo de energía «Mejor rendimiento».
