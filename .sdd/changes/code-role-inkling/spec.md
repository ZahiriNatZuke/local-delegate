# Specification: Rol code con Inkling 2 Mini y razonamiento por modelo

## Summary

El rol `code` usa por defecto `inkling2-mini`. Como ese modelo razona siempre, el producto trae
para él valores de razonamiento propios (esfuerzo `minimal`, presupuesto 4 096 tokens y el
muestreo con el que se midió), que se suman al tope de salida de cada llamada y que el usuario
puede pisar con el fichero o la variable de siempre. Una respuesta sin contenido tras razonar es un
error legible, nunca un éxito vacío. `doctor` propone volver al modelo anterior cuando el backend
no sirve el nuevo.

## Requirements

- **REQ-001** — Sin `LOCAL_DELEGATE_MODEL_CODE`, el modelo del rol `code` es `inkling2-mini`; con la variable, manda la variable.
  - Request: "Que el rol code de local-delegate use Inkling 2 Mini en lugar de Qwen3.6-35B-A3B"
  - Verify: test `tests/test_code_role_inkling.py::test_code_default_is_inkling`

- **REQ-002** — Un rol cuyo modelo es `inkling2-mini` resuelve, sin fichero ni variable, `enable_thinking=true`, `reasoning_budget_tokens=4096`, `reasoning_effort=minimal` y `temperature=1.0` con fuente `model`; el fichero y la variable pisan clave a clave (fuente `file`/`env`); un rol con otro modelo no recibe ninguno de esos valores.
  - Request: "manejando bien un modelo que razona siempre"
  - Verify: test `tests/test_code_role_inkling.py` (casos `model_defaults_*`)

- **REQ-003** — Toda llamada real del rol `code` a `inkling2-mini` lleva `max_tokens` = tope de la tool + 4 096, `reasoning_budget_tokens`, `reasoning_effort` y `chat_template_kwargs.enable_thinking=true`; vale para `local_explain_code` (directo y troceado), `local_boilerplate` y `local_commit_msg`.
  - Request: derived: el razonamiento se comería los 700 tokens de `local_explain_code` (evidencia P4)
  - Verify: test `tests/test_code_role_inkling.py` (casos `body_*`)

- **REQ-004** — Los valores de fuente `model` siguen al modelo **destino** de cada llamada real: si la llamada salta a otro modelo (respaldo), su cuerpo no lleva las claves de fuente `model` del modelo del rol (y sí las del destino, si las tiene); las de fichero o variable siguen como hoy. También reciben los del destino un rol sin valores que salta a `inkling2-mini` (p. ej. `long` → `code`) y `local_delegate` con `model="inkling2-mini"` (sin valores de rol, REQ-013 de `backend-extra-params`). Un destino sin valores propios recibe el cuerpo de hoy.
  - Request: derived: el muestreo y el razonamiento de Inkling no deben llegar a otro modelo
  - Verify: test `tests/test_code_role_inkling.py::test_model_defaults_not_sent_to_fallback`

- **REQ-005** — El texto de la tool es solo `message.content`: el `reasoning_content` nunca aparece en la respuesta. Una respuesta que agota el tope razonando (contenido vacío, `finish_reason=length`, razonamiento no vacío) llega a la tool como el error de configuración de hoy (`config_max_tokens`), sin respaldo que lo tape, nunca como texto vacío. El vacío con `finish_reason=stop` sigue como hoy: es una decisión registrada (`tests/test_failures.py::test_empty_content_with_reasoning_that_ended_well_is_not_a_failure`) y con el presupuesto el servidor cierra el razonamiento y responde.
  - Request: derived: el encargo pide que una respuesta vacía por agotar el razonamiento no sea un éxito silencioso
  - Verify: test `tests/test_code_role_inkling.py` (casos `reasoning_*`, controles de regresión: el comportamiento ya existe y se fija con el modelo nuevo)

- **REQ-006** — Si el backend no sirve el modelo de `code` y sí `qwen36-35b-a3b`, `doctor` (`backend.role_models`) da `warn` con el remedio `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b`; si no sirve ninguno, el `warn` de hoy sin ese remedio.
  - Request: derived: precedente de `vision-default-qwen36` para quien no tenga la entrada nueva
  - Verify: test `tests/test_code_role_inkling.py` (casos `doctor_*`)

- **REQ-007** — `backend-params show`, `doctor` y `local_status` nombran la fuente `model` de cada clave que venga del modelo, en es y en; el panel no la pinta como «fichero».
  - Request: derived: el usuario tiene que ver de dónde salen los valores que viajan
  - Verify: test `tests/test_code_role_inkling.py` (casos `source_*`)

- **REQ-008** — El llama-swap de producción de esta PC sirve `inkling2-mini` (grupo `swap`), con respaldo `config.yaml.pre-inkling-20261129.bak` y un comentario fechado con las cifras; `qwen36-35b-a3b-vision` sigue.
  - Request: derived: encargo del 2026-11-29 (entorno de producción)
  - Verify: cmd `/v1/models` de llama-swap lista `inkling2-mini` y `qwen36-35b-a3b-vision`

- **REQ-009** — En vivo, por el daemon con ventana `test-window`: 3 llamadas de `local_explain_code` con respuesta conocida aciertan, y `local_boilerplate` y `local_commit_msg` dan salida útil; además un `local_explain_code` troceado, un `local_commit_msg` troceado (tiempos frente al corte de 120 s del cliente y los 95 s del commit) y un `local_extract` con un campo de líneas; se anotan tiempos y tokens, y el razonamiento no pasa de 4 096 tokens.
  - Request: derived: verificación en vivo exigida por el encargo
  - Verify: manual tabla en `verification.md`

- **REQ-010** — CHANGELOG («Sin publicar»), README y `docs/wiki/` describen el defecto nuevo, la fuente `model` y cómo volver a Qwen.
  - Request: derived: regla de las tres superficies de documentación
  - Verify: review diff de docs

- **REQ-011** — Ningún test existente cambia salvo los que fijan el defecto viejo de `code` o el conjunto `ALLOWED_MODELS`, cada uno nombrado en `verification.md`; la suite completa pasa.
  - Request: derived: regla de no regresiones
  - Verify: cmd `pytest` completo y `git diff --stat tests/`

- **REQ-012** — Un modelo con valores propios (`MODEL_DEFAULTS`, los que razonan siempre) nunca se manda sin razonamiento por el control de contexto (mandar `enable_thinking:false` no lo para y solo quita el presupuesto del tope), tampoco con el contexto estimado de 8 192 de una máquina sin la config de llama-swap; y `context_warnings` no le da `context_overflow` (sí `context_estimated` cuando lo es). Si de verdad no cabe, el backend responde su error de contexto.
  - Request: derived: revisión del plan (Mac y backends sin config de llama-swap)
  - Verify: test `tests/test_code_role_inkling.py::test_inkling_keeps_reasoning_without_a_known_context`

- **REQ-013** — `qwen36-35b-a3b` (`MODEL_CODE_PREVIOUS`) sigue en `ALLOWED_MODELS`: `local_delegate(model="qwen36-35b-a3b")`, la afinidad de `local_translate` y una cadena de respaldo que lo nombre siguen funcionando.
  - Request: derived: revisión del plan (compatibilidad)
  - Verify: test `tests/test_code_role_inkling.py::test_the_previous_default_is_one_constant` y suite de afinidad y cadenas sin cambios

## Acceptance scenarios

### Scenario: explicar código con Inkling

- **Given** el defecto de `code` sin fichero ni variable
- **When** `local_explain_code` pide 700 tokens
- **Then** el cuerpo lleva `max_tokens=4796`, `reasoning_budget_tokens=4096`, `reasoning_effort=minimal`, `temperature=1.0` y `enable_thinking=true`, y la respuesta es solo el `content`

### Scenario: el usuario vuelve a Qwen

- **Given** `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b`
- **When** cualquier tool del rol `code` llama al backend
- **Then** el cuerpo es el de hoy, byte a byte

### Scenario: el modelo no llega a responder

- **Given** una respuesta 200 con `content=""`, `finish_reason=length` y `reasoning_content` no vacío
- **When** `local_explain_code` la recibe
- **Then** devuelve el error de configuración (`max_tokens` agotado razonando), sin respaldo, no texto vacío como éxito

## Edge cases and failure behavior

- Fichero con `code.enable_thinking=false`: manda el fichero; el presupuesto de modelo deja de sumarse (regla de hoy de `to_body`).
- Llamada que no cabe en el contexto: para un modelo sin `MODEL_DEFAULTS` se apaga el razonamiento de esa llamada como hoy (REQ-023 de `backend-extra-params`); un modelo con `MODEL_DEFAULTS` (que razona siempre) nunca se apaga por esa comprobación (REQ-008).
- Respaldo a otro modelo: sin claves de modelo (REQ-004).
- Sin config de llama-swap (contexto estimado 8 192): el razonamiento de Inkling sigue encendido (REQ-012); una entrada cerca de `MAX_CHARS_CODE` (20 000 caracteres ≈ 10 000 tokens con el margen ×2, + tope + 4 096) cabe en 16 384 con poco margen; si no cabe, error de contexto del backend, legible.
- Valores de modelo: no se «quitan» con `unset`/`reset` (no están en el fichero); se pisan con `backend-params set` (p. ej. `temperature 0.2`). `set code enable_thinking on` sigue pidiendo presupuesto en el fichero o la variable aunque el modelo ya lo traiga (regla de hoy, documentada).
- El vacío con `finish_reason=stop` tras razonar sigue siendo éxito vacío (decisión registrada del 2026-09-15); el resultado del brief «nunca un éxito vacío» se cumple para el caso medido (`length`).
- Plazos: `local_commit_msg` troceado ya corta su map a los 95 s y redacta con lo leído; `local_explain_code` troceado no tiene tope propio y cuenta con el latido de progreso (#479) frente al corte del cliente; se mide en REQ-009.

## Non-functional requirements

- Sin dependencias nuevas; claves y fuentes en inglés; textos en es y en.
- Nada de valores en avisos ni logs que no estuvieran ya.

## Non-goals

- Cambiar `vision`, `mechanical` o `long`; unificar `code` y `vision`; release.

## Traceability

Every requirement maps to a task in `plan.md` and to one row in `verification.md`;
`personal-harness sdd check <slug>` proves it.
