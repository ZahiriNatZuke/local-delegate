# Implementation plan: Rol code con Inkling 2 Mini y razonamiento por modelo

## Approach

Reutilizar la maquinaria de `backend-extra-params` (que ya suma el presupuesto al tope y lo aplica
en cada llamada real) añadiendo una tercera fuente, la más baja: **valores por modelo**
(`backend_params.MODEL_DEFAULTS`, clave = id del modelo). Se resuelven para el modelo configurado
de cada rol en `_compute`, debajo del fichero y de la variable, con fuente `model`. Así un usuario
que cambie `MODEL_CODE` a Qwen recibe el cuerpo de hoy sin tocar nada, y quien quiera otro
presupuesto lo pone con `backend-params set` como siempre.

`body_for(model, …)` recalcula los valores **para el modelo destino** de cada llamada real
(`backend_params.values_for_model`): quita las claves de fuente `model` y pone las del destino
(`MODEL_DEFAULTS[model]`) donde ni el fichero ni la variable dieron valor. Así el respaldo a Qwen
no recibe el muestreo ni el razonamiento de Inkling, y el control de contexto usa el presupuesto
efectivo de esa llamada.

`failures` no cambia: el vacío + `length` + razonamiento ya es el error de configuración y no se
tapa con respaldo; se fija con tests sobre el modelo nuevo. El vacío con `stop` es una decisión
registrada (`tests/test_failures.py:152`) que no se toca. `doctor` copia el patrón de
`vision-default-qwen36` con `config.MODEL_CODE_PREVIOUS`.

Alternativa descartada: subir a mano los `max_tokens` de cada tool. Duplica en cinco sitios lo que
`to_body` ya hace y castiga a quien use un modelo sin razonamiento.

## Ordered tasks

- [ ] T1 — Defecto `MODEL_CODE=inkling2-mini` y `MODEL_CODE_PREVIOUS=qwen36-35b-a3b` (REQ-001)
  - Files or modules: `src/local_delegate/config.py`
  - Verification: `test_code_default_is_inkling` (con y sin variable, recargando `config`)
  - Depends on: none
- [ ] T2 — Fuente `model` en `backend_params` (`MODEL_DEFAULTS`, `SOURCE_MODEL`, `_compute` y clave de caché con los modelos de los roles) (REQ-002)
  - Files or modules: `src/local_delegate/backend_params.py`
  - Verification: casos `model_defaults_*` (defecto, fichero pisa, variable pisa, otro modelo sin valores)
  - Depends on: T1
- [ ] T3 — `_RoleParams` por destino: valores de modelo del destino real; contexto con el presupuesto efectivo de la llamada (REQ-003, REQ-004)
  - Files or modules: `src/local_delegate/backend_params.py` (`values_for_model`), `src/local_delegate/server.py` (`_RoleParams`, `_backend_params_log_fields`)
  - Verification: casos `body_*` (explain directo y troceado, boilerplate, commit) con backend falso que captura el cuerpo; `test_model_defaults_not_sent_to_fallback`
  - Depends on: T2
- [ ] T4 — Fijar con tests que `reasoning_content` no llega al texto y que agotar el tope razonando es error sin respaldo (REQ-005)
  - Files or modules: `tests/test_code_role_inkling.py` (sin cambio en `failures.py`)
  - Verification: casos `reasoning_*` (controles de regresión)
  - Depends on: none
- [ ] T5 — `doctor` propone `qwen36-35b-a3b` para `code` (REQ-006)
  - Files or modules: `src/local_delegate/checks.py`, `resources/i18n/{es,en}/doctor.json`
  - Verification: casos `doctor_*`
  - Depends on: T1
- [ ] T6 — Fuente `model` en `show`, `doctor`, `local_status`, log del evento y panel (REQ-007)
  - Files or modules: `cli.py`, `doctor.py`, `server.py` (status), `web/metrics.py`, `resources/i18n/{es,en}/{cli,mcp,panel,doctor}.json`
  - Verification: casos `source_*`; paridad i18n existente
  - Depends on: T2
- [ ] T7 — Ajustar solo los tests que fijan el defecto viejo de `code` y correr la suite completa y el lint por el cerrojo (REQ-011)
  - Files or modules: `tests/conftest.py` (fija `LOCAL_DELEGATE_MODEL_CODE` de la suite), `tests/test_environment_isolation.py`, `tests/test_panel_stdio_token_and_empty_host.py`, `tests/test_corpus.py`, `scripts/build_corpus.py` (frontera de modelo 0.56.0), `scripts/data/spanish_lexicon.json`; nuevo `test_production_default_leaves_other_models_untouched` (con el defecto del paquete, una llamada `mechanical` lleva el cuerpo de hoy entero, sin `backend_params` en el evento ni reintento 400)
  - Verification: `pytest` completo, `ruff check .`, `ruff format --check .`, `scripts/check_local.py`
  - Depends on: T1–T6
- [ ] T8 — Docs: CHANGELOG, README, `docs/wiki/Configuration.md` y páginas que nombren el defecto de `code` (REQ-010)
  - Files or modules: `CHANGELOG.md`, `README.md`, `docs/wiki/*.md`, `docs/recipes/*.md`, `examples/.env.example`, `src/local_delegate/resources/skills/local-delegation/SKILL*.md`
  - Verification: review del diff
  - Depends on: T1–T6
- [ ] T9 — Entrada `inkling2-mini` en el llama-swap de producción con respaldo y comentario (REQ-008)
  - Files or modules: `D:\Projects\llms\llama-swap\config.yaml` (fuera del repo)
  - Verification: `/v1/models` por el daemon (`local_status`)
  - Depends on: none
- [ ] T11 — Modelo que razona siempre: sin apagado por contexto en `body_for` ni `context_overflow` en `context_warnings`; `_role_params_for` crea `_RoleParams` también sin valores de rol (respaldo y modelo explícito) y el evento sigue igual sin valores de rol (REQ-012, REQ-004)
  - Files or modules: `server.py` (`body_for`, `_role_params_for`, `_backend_params_log_fields`), `backend_params.py` (`context_warnings`)
  - Verification: `test_inkling_keeps_reasoning_without_a_known_context`, `test_a_role_without_values_hopping_to_inkling_gets_inkling_values`, `test_explicit_inkling_gets_its_own_values_and_no_role_values`
  - Depends on: T3
- [ ] T12 — `MODEL_CODE_PREVIOUS` en `ALLOWED_MODELS` (REQ-013)
  - Files or modules: `config.py`
  - Verification: `test_the_previous_default_is_one_constant` y suite completa (afinidad, cadenas, `local_delegate`)
  - Depends on: T1
- [ ] T10 — Prueba en vivo por el daemon con `test-window`: 3 `local_explain_code` con respuesta conocida, `local_boilerplate`, `local_commit_msg`, un `local_explain_code` troceado, un `local_commit_msg` troceado y un `local_extract` con campo de líneas; tiempos frente a los 120 s del cliente y los 95 s del map de commit, y tokens de razonamiento ≤ 4 096. Plan B: si el `local_explain_code` troceado pasa de 120 s, se anota como límite en `verification.md` y va al backlog, sin bloquear (REQ-009)
  - Files or modules: ninguno (instalación `uv tool` desde el repo y reinicio del daemon)
  - Verification: tabla en `verification.md`
  - Depends on: T7, T9

## Test strategy

- Unit: `backend_params` (fuente `model`), `failures` (clasificación), `checks` (doctor) en `tests/test_code_role_inkling.py`.
- Integration: tools con backend falso que captura el cuerpo (patrón de `tests/test_backend_params_server.py`).
- End-to-end or manual: T10 contra llama-swap real.
- Control negativo: cada test nuevo se corre contra `main` sin el cambio y debe fallar (se anota en `verification.md`).
- Security and secret scanning: pre-commit (gitleaks) y GitGuardian del PR.

## Migration and compatibility

- Cambio de defecto: quien no tenga `inkling2-mini` en su backend ve el `warn` de `doctor` con el
  remedio `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b`. Va en el CHANGELOG como cambio de
  comportamiento.
- `ALLOWED_MODELS` conserva `qwen36-35b-a3b` (REQ-013): `local_delegate` con ese modelo, la
  afinidad de `local_translate` y las cadenas que lo nombren no cambian.
- Máquinas sin config de llama-swap (la Mac, Ollama, remoto): Inkling no se apaga por el contexto
  estimado (REQ-012); `doctor` muestra `context_estimated` como información.
- Vuelta atrás en esta PC: la variable en el lanzador o restaurar `config.yaml.pre-inkling-20261129.bak`.
- El fichero `backend-params.json` no cambia de formato.

## Plan review

- [x] Every requirement maps to at least one task and verification step.
- [x] Risky or destructive operations have safeguards and rollback.
- [x] Dependencies and configuration changes are explicit.
- [x] The plan does not include unrelated work.
