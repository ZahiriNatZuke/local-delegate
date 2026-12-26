# Latencia del sondeo del hook a tres proveedores (REQ-006)

Medido el 2026-12-23 23:53 (hora de Uruguay) desde la PC de desarrollo, sin proxy del entorno y **sin
ninguna clave ni dato**: solo `GET /models` (saludo TLS y respuesta, que puede ser un 401). 20 muestras
por origen.

```
uv run python scripts/measure_hook_latency.py --probe-url https://openrouter.ai/api/v1 \
  --probe-url https://api.openai.com/v1 --probe-url https://api.groq.com/openai/v1 --samples 20 --timeout 5
```

| Origen | Respuestas | Mínimo | Mediana | p95 | Máximo | Plazo recomendado |
| --- | --- | --- | --- | --- | --- | --- |
| `openrouter.ai` | 20/20 | 0,135 s | 0,152 s | 0,170 s | 0,318 s | 0,3 s |
| `api.openai.com` | 20/20 | 0,238 s | 0,271 s | 0,309 s | 0,310 s | 0,46 s |
| `api.groq.com` | 20/20 | 0,067 s | 0,076 s | 0,096 s | 0,172 s | 0,3 s |

## Conclusión

**Los valores por defecto (0,3 s local, 1,5 s remoto, 3,0 s de pago) no cambian.** El plazo que la medición
recomienda para una API de pago es como mucho 0,46 s, muy por debajo de los 3,0 s actuales; el máximo visto
es 0,318 s. Es una sola máquina y una sola conexión, así que no justifica acortar los plazos de remoto ni de
pago: la holgura cubre redes peores y arranques en frío que aquí no se han medido.

El criterio de los 250 ms (un backend remoto sano a 250 ms no se da por caído) lo comprueba
`tests/test_hook_probe_timeout.py::test_healthy_backend_at_250ms_is_available_for_a_remote_origin`.
