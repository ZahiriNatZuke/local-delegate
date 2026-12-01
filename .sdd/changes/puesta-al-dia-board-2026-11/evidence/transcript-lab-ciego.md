# Transcripts: resumen crudo frente a condensado, a ciegas (T78, REQ-089)

2026-12-01, laboratorio en el 9595 con `qwen38-27b-long` para los dos caminos y la GPU libre. Tres sesiones de
Claude Code de este repo (255 KB, 424 KB y 556 KB; el contenido no sale del equipo). Hoja ciega con A/B al azar
(semilla 20261130) y la clave aparte; juez = agente sin acceso a la clave ni a las sesiones.

| | Condensado (por programa) | Crudo |
|---|---|---|
| Preferido | 3 de 3 | 0 de 3 |
| Inventa | 0 de 3 | 1 de 3 |
| Útil para retomar la sesión | 3 de 3 | 1 de 3 |
| Tiempo del resumen | 2,5 s a 4,2 s | 158 s a 293 s |

Veredicto: condensar antes de resumir gana en calidad y es entre 35 y 70 veces más rápido en estas sesiones; se
queda como camino por defecto para transcripts JSONL. Las cifras por sesión están en `transcript-lab.json` (corrida
anterior) y en la salida de esta corrida, fuera del repo por privacidad.
