# Laboratorio del verificador (T64, REQ-082)

Pregunta: ¿puede un modelo de decisión abierto decir si la salida de una tool de texto es fiel a su
entrada? Script: `scripts/verifier_lab.py`. No toca `src/` y no descarga nada: el modelo y el endpoint
se pasan por argumento.

## Reglas fijadas antes de la primera corrida

1. **Disponibilidad primero.** `--check` hace un solo `GET <endpoint>/models`; si el modelo no figura,
   se escribe el límite y no se corre nada más.
2. **Corpus etiquetado por la batería de fidelidad** (`scripts/fidelity_suite.py`, T1): por cada caso,
   `recorded_bad.txt` = infiel y `recorded_good.txt` = fiel. El script comprueba que los checkers
   coinciden con esa etiqueta; si no, se niega a correr.
3. **Criterio** (constante `CRITERION`, no se cambia entre iteraciones): recall de lo infiel >= 0,80;
   falsos positivos sobre lo fiel <= 0,10; respuestas sin JSON válido <= 0,10.
4. **Como mucho dos iteraciones.** Un `--round 3` se rechaza. Entre la 1 y la 2 solo se cambia el
   prompt (`PROMPT`), y se anota qué y por qué en la hoja.
5. **Resultado**: `pass` o `limit` con las cifras que fallaron; se copia a
   `.sdd/changes/puesta-al-dia-board-2026-11/evidence/`.

## Cómo correrlo (lo decide la sesión principal; gasta tiempo de backend)

```bash
uv run python scripts/verifier_lab.py --model <id> --endpoint http://127.0.0.1:<puerto>/v1 --check
uv run python scripts/verifier_lab.py --model <id> --endpoint <url> --dry-run
uv run python scripts/verifier_lab.py --model <id> --endpoint <url> --run --round 1 \
    --out benchmarks/verificador-2026-11/round1.json
```

Máquina tranquila (sin otro modelo cargado ni agentes pesados). Los tests
(`tests/test_verifier_lab.py`) usan un modelo simulado y no llaman a ningún backend.

## Límites conocidos

El corpus son las respuestas grabadas de las fallas ya conocidas (una mala y una buena por caso), así
que mide si el modelo reconoce esas clases de falla, no su tasa de error en producción.
