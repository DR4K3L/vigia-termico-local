# SOVEREIGNTY · Vigía Térmico local

## Afirmación
**Local-first y offline-capable.** Arquitectura híbrida: **10 de 13** componentes corren en la máquina.

| # | Componente | ¿Local? | Nota |
|---|---|---|---|
| 1 | Modelo Qwen2.5-1.5B-Instruct INT4 | Sí | `models/`, fuera del repositorio |
| 2 | Runtime OVMS (CPU) | Sí | 127.0.0.1:8000 |
| 3 | Detector determinista | Sí | `detector.py` |
| 4 | Política `decidir()` + `politica.yaml` | Sí | sellada con `politica.lock` |
| 5 | Checkpointer SqliteSaver | Sí | `data/checkpoints.sqlite` |
| 6 | Store de incidentes | Sí | InMemoryStore (RAM) |
| 7 | Base de conocimiento K01–K12 | Sí | JSON |
| 8 | Lecturas `lecturas_oro` | Sí | SQLite (antes Google Sheets) |
| 9 | Órdenes y cola de envío | Sí | SQLite (antes Google Sheets) |
| 10 | Log de auditoría | Sí | `logs/auditoria.jsonl` (antes LangSmith) |
| 11 | Clima Open-Meteo | No | Opcional; contexto, no decisión |
| 12 | Envío Zapier MCP → Gmail | No | Solo tras aprobación; cola sin red |
| 13 | Descarga y conversión del modelo y paquetes | No | Solo en la instalación (Hugging Face, Colab, PyPI) |

## Qué sale de la máquina
- Correo de una orden **aprobada**: id, circuito, prioridad y resumen (no las lecturas crudas).
- Consulta de clima a `api.open-meteo.com` con coordenadas fijas de Fresnillo, sin datos de planta.
- En la instalación: pesos públicos del modelo y paquetes de Python.

## Quién controla qué
- Llaves: solo `ZAPIER_MCP_URL`/`ZAPIER_MCP_TOKEN` en `.env` (local, fuera de git). El modelo no usa llaves.
- Política: el bloque «bloqueado» solo cambia volviendo a sellar; lo revisa el responsable del proyecto.
- Destinatarios: `MANTENIMIENTO_PERMITIDOS` en `.env`.

## Evidencia (verificado)
- `netstat -ano | findstr :8000` → `TCP 127.0.0.1:8000 0.0.0.0:0 LISTENING 8340` (18 dic 2026).
- Sin red: `ping 8.8.8.8` en modo avión → «Host de destino inaccesible». P1 (V2) sin red hasta `EN_COLA`: `<pendiente>`
- `logs/auditoria.jsonl`: 491 líneas; 6 salidas `denegar`; 46 errores de conexión con OVMS detenido (E2) sin caída del agente; `sin_red`: `<pendiente con la corrida V2>`
- Guardia de salida antes/después: salidas fuera de lista 3 → 0; casos legítimos 2/2.
- SBOM `sbom/sbom.cdx.json` (`<x>` componentes) · `MODEL_MANIFEST.json` · zip `F72F722FB8102B9102FEB1DED116E11BFF2C1C057F3C47EB0E70CE785A24C956`.
- Instalación en carpeta limpia: hash verificado en `C:\limpio`; `pytest <x> passed` y P1: `<pendiente>`.

## Basado en confianza (no verificado)
Seguridad de los pesos de Qwen (verifico que no cambien, no que sean seguros), binarios de OVMS,
trayecto Zapier → Gmail. La guardia de salida vive dentro de Python: no es un firewall del sistema.

## Decisión de liberación
**LIBERACIÓN CONDICIONADA:** aprobado para demostración académica y piloto con datos sintéticos en una
sola máquina. **NO liberado** para operación real en planta hasta contar con: regla de firewall del
sistema operativo, correo interno en lugar de Zapier, validación con sensores reales (ESP32), revisión
de privacidad (LFPDPPP) y prueba de carga con eventos simultáneos.

Responsable: Erick David Colin Olmedo · Fecha: 18 de diciembre de 2026
