# Result review: Rol code con Inkling 2 Mini y razonamiento por modelo

## Review level

- Level: deep
- Judges: result-reviewer-A, result-reviewer-B (2026-11-29, independientes, sin Bash)
- Security reviewer: yes
- Verdict: conforms-with-notes

## Specification comparison

| Requirement | Implemented | Verified | Notes |
| --- | --- | --- | --- |
| REQ-001 | yes | yes | ver verification.md |
| REQ-002 | yes | yes | ver verification.md |
| REQ-003 | yes | yes | ver verification.md |
| REQ-004 | yes | yes | ver verification.md |
| REQ-005 | yes | yes | ver verification.md |
| REQ-006 | yes | yes | ver verification.md |
| REQ-007 | yes | yes | ver verification.md |
| REQ-008 | yes | yes | evidencia manual en vivo (verification.md) |
| REQ-009 | yes | yes | evidencia manual en vivo (verification.md) |
| REQ-010 | yes | yes | ver verification.md |
| REQ-011 | yes | yes | ver verification.md |
| REQ-012 | yes | yes | ver verification.md |
| REQ-013 | yes | yes | ver verification.md |

## Findings

<!-- Status: confirmed (both judges), suspected (one judge), escalated (judges contradict; the user
decides and the decision goes in Resolution). -->

| ID | Finding | Judge A | Judge B | Status | Resolution |
| --- | --- | --- | --- | --- | --- |
| F-1 | El test del troceado solo comprueba `max_tokens > BUDGET`, no tope de la tool + 4 096 (`tests/test_code_role_inkling.py:233`) | sí | sí | confirmed | seguimiento no bloqueante: afinar el test |
| F-2 | El test del razonamiento agotado usa un fallo ya armado, no la respuesta HTTP real (`:430`); la forma real la cubre `length-with-reasoning.json` | sí | sí | confirmed | seguimiento no bloqueante |
| F-3 | El evento no lleva `backend_params` cuando un rol sin valores salta a Inkling (`server.py:4373`) | sí | sí | confirmed | a propósito según el comentario; seguimiento: que el panel lo explique |
| F-4 | `_role_model` quita espacios del id y `_env` no: con `LOCAL_DELEGATE_MODEL_CODE="inkling2-mini "` `show` dice valores de modelo que la llamada no lleva | no | sí | suspected | bajo: llama-swap rechazaría ese id; seguimiento |
| F-5 | conftest fija `code` en Qwen: el camino de producción con `_RoleParams` solo lo cubre un test | sí | no | suspected | seguimiento no bloqueante |

Seguridad: sin debilidades explotables (el razonamiento solo se cuenta, `MODEL_DEFAULTS` es constante, `ALLOWED_MODELS` añade solo el defecto anterior).

## Required follow-up

- Ninguno bloqueante. F-1 a F-5 van a una tarjeta del Project 3. Vigilar en el panel el tiempo del rol `code` tras publicar.
