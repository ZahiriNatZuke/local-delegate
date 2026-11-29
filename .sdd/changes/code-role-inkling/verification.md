# Verification: Rol code con Inkling 2 Mini y razonamiento por modelo

## Environment

- Revision: rama `feat/code-role-inkling` sobre `main` 05e2c7b9 (el commit del PR lo fija)
- Relevant runtime and tool versions: Python 3.11 (`.venv`), llama.cpp b12845, llama-swap del daemon, Inkling 2 Mini IQ3_S con `--ctx-size 16384`

## Evidence

<!-- One row per requirement. Result is pass, fail or skip; skip needs evidence explaining why. -->

| Requirement | Check performed | Result | Evidence |
| --- | --- | --- | --- |
| REQ-001 | `tests/test_code_role_inkling.py::test_code_default_is_inkling`, `test_the_variable_still_chooses_qwen` | pass | suite completa 8980 passed |
| REQ-002 | `tests/test_code_role_inkling.py` casos `model_defaults_*` (7) | pass | suite completa; `doctor` en vivo: `code: temperature=1.0 (modelo), enable_thinking=on (modelo), reasoning_budget_tokens=4096 (modelo), reasoning_effort=minimal (modelo)` |
| REQ-003 | `tests/test_code_role_inkling.py` casos `body_*` (directo, troceado, boilerplate, commit, Qwen igual que hoy) | pass | suite completa; en vivo el evento lleva `backend_params` con los 4 valores |
| REQ-004 | `tests/test_code_role_inkling.py::test_model_defaults_not_sent_to_fallback`, `test_a_role_without_values_hopping_to_inkling_gets_inkling_values`, `test_explicit_inkling_gets_its_own_values_and_no_role_values`, `test_production_default_leaves_other_models_untouched` | pass | suite completa |
| REQ-005 | `tests/test_code_role_inkling.py::test_reasoning_content_never_in_the_answer`, `test_reasoning_that_runs_out_is_an_error_not_an_empty_success` | pass | suite completa; en vivo ninguna respuesta trae el razonamiento |
| REQ-006 | `tests/test_code_role_inkling.py` casos `doctor_*` (3) | pass | suite completa |
| REQ-007 | `tests/test_code_role_inkling.py` casos `source_*` (es y en, show, status/doctor, evento, panel) | pass | suite completa; `doctor` en vivo marca «(modelo)» |
| REQ-008 | `local-delegate doctor` contra el llama-swap de producción | pass | `[ OK ] modelo de cada rol: servidos en /models: ... code: inkling2-mini, vision: qwen36-35b-a3b-vision`; respaldo `config.yaml.pre-inkling-20261129.bak` |
| REQ-009 | 9 llamadas reales por el daemon (`/mcp`), ventana `w-20261129T172550Z` (14:25–14:32, hora de Uruguay) | pass | tabla «Prueba en vivo» abajo |
| REQ-010 | revisión del diff de CHANGELOG, README, `docs/wiki/Configuration.md`, `docs/wiki/Tools.md`, receta y `.env.example` | pass | fila de `code` y sección «Valores de modelo»; cómo volver a Qwen con `LOCAL_DELEGATE_MODEL_CODE` |
| REQ-011 | `pytest` completo y `git diff --stat tests/` | pass | 8980 passed, 31 skipped (248,9 s); tests cambiados nombrados en «Deviations» |
| REQ-012 | `tests/test_code_role_inkling.py::test_inkling_keeps_reasoning_without_a_known_context` | pass | suite completa |
| REQ-013 | `tests/test_code_role_inkling.py::test_the_previous_default_is_one_constant` y suites de afinidad y cadenas | pass | suite completa sin cambios en esas suites |

## Prueba en vivo (REQ-009)

Daemon instalado desde la rama (`uv tool install --force --reinstall --no-cache ".[llamaswap]"`), ventana `w-20261129T172550Z`, 14:25–14:32 hora de Uruguay. Todas las llamadas fueron a `inkling2-mini`, con `backend_params` de fuente `model` en el evento.

| Caso | Tool | Resultado | Tiempo (s) | Tokens entrada | Tokens salida | Caracteres de razonamiento | Trozos |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `f([3, 1, 3, 2])` → `[3, 2]` | `local_explain_code` | acierta | 14,4 (en frío) | 145 | 360 | 572 | 1 |
| `g('a1b22c3')` → `3221` | `local_explain_code` | acierta | 7,2 | 146 | 432 | 903 | 1 |
| `h(10)` → `33` | `local_explain_code` | acierta | 6,9 | 167 | 411 | 542 | 1 |
| `slugify` (se ejecuta el fichero escrito) | `local_boilerplate` | correcto | 5,7 | 106 | 313 | 761 | 1 |
| diff pequeño (`clamp`) | `local_commit_msg` | útil | 5,7 | 238 | 324 | 905 | 1 |
| `pace.py` (umbral 0.5, ventana 50) | `local_explain_code` | acierta | 17,5 | 4536 | 761 | 1051 | 1 (cabe entero) |
| `residency.py` 42 KB (2.0 GB, 5 intentos) | `local_explain_code` | acierta | 80,3 | 19561 | 3189 | 7847 | 5 |
| diff de la rama (`src/`) | `local_commit_msg` | útil | 59,5 | 12974 | 2754 | 3428 | 3 |
| campo de líneas en `footprint.py` | `local_extract` | `_tokens` 42–73 | 15,0 | 2297 | 717 | 2155 | 1 |

- El troceado más largo (80 s) queda bajo el corte de 120 s del cliente; el commit troceado (59,5 s) bajo los 95 s del map. No hizo falta el plan B.
- El razonamiento por llamada queda muy por debajo del presupuesto: la llamada única que más razonó fueron 2 155 caracteres (`local_extract`, ≈ 550 tokens) y el troceado de 5 trozos promedia ≈ 1 300 por llamada, frente a 4 096 tokens de presupuesto.
- `pace.py` no se troceó (4 536 tokens caben en una llamada): por eso se añadió `residency.py` como caso troceado de verdad.

## Commands

| Command | Run | Result | Evidence |
| --- | --- | --- | --- |
| `pytest -n 4` (por `pesado.sh`) | 2026-11-29 14:01 | pass | 8980 passed, 31 skipped |
| `ruff check .` · `ruff format --check .` · `scripts/check_local.py` | 2026-11-29 14:25 | pass | All checks passed; 539 files already formatted; OK |
| `personal-harness sdd check code-role-inkling` | 2026-11-29 | pass | ok |

## Quality checks

- [x] Project-native tests pass.
- [x] Lint, formatting, type checking, and build checks pass where applicable.
- [x] Secret scanning passes. (checks `secrets` y GitGuardian del PR #740 en verde)
- [x] No unrelated changes are present.

## Deviations and residual risk

- Tests existentes cambiados (REQ-011), solo estos: `tests/conftest.py` (la suite fija `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b` para que los tests que nombran el modelo de `code` sigan como estaban), `tests/test_environment_isolation.py` (la variable fijada entra en su lista), `tests/test_panel_stdio_token_and_empty_host.py` (el defecto de `MODEL_CODE` pasa a `inkling2-mini`), `tests/test_corpus.py` (los avisos de cambio de modelo se separan de los de prompt); y fuera de `tests/`: `scripts/build_corpus.py` (frontera de modelo 0.56.0) y `scripts/data/spanish_lexicon.json` (palabras inglesas nuevas).
- `LOCAL_DELEGATE_LOG` aparte para el daemon no es viable (el lanzador vive fuera del repo y un daemon aparte daría 401 sin la clave): la prueba se marcó con `test-window`, que el panel aparta.
- El daemon de esta PC queda con el código de la rama (no publicado) hasta que se mezcle o se reinstale la 0.55.0.
- Riesgo residual: con `temperature=1.0` las respuestas varían entre corridas; 9 de 9 acertaron, pero es una muestra pequeña.
