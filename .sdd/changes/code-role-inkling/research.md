# Research: Rol code con Inkling 2 Mini y razonamiento por modelo

Nivel `standard`: cambia el modelo por defecto de un rol (contrato visible en `doctor`,
`local_status` y la wiki) y el contrato de razonamiento del cuerpo de la petición.

## Current behavior

- **Modelo del rol `code`**: `config.MODEL_CODE = _env("LOCAL_DELEGATE_MODEL_CODE", "qwen36-35b-a3b")`
  (`src/local_delegate/config.py:300`). En esta PC el lanzador del daemon
  (`D:\Projects\llms\llama-swap\start-local-delegate-secure.ps1:42`) solo fija `MODEL_VISION`; el
  rol `code` usa el defecto del paquete.
- **Tools que van por `code`** (`server.py`): `local_boilerplate` (`:9619`, `max_tokens=1536`,
  temp 0,1), `local_commit_msg` troceado (`:10002`) y directo (`:10045`, `COMMIT_MAX_TOKENS`, temp
  0,2), `local_explain_code` troceado (`:10430`, `_explain_map_max_tokens`) y directo (`:10454`,
  `max_tokens=700`). `local_extract` manda a `code` los campos de líneas de un índice de código
  (`server.py:9099-9104`).
- **Parámetros por rol** (SDD `backend-extra-params`): `backend_params.effective(role)`
  (`backend_params.py:753`) resuelve fichero `LOG_DIR/backend-params.json` < variable
  `LOCAL_DELEGATE_BACKEND_PARAMS`, clave a clave (`_compute`, `:695-713`). Sin valores, el cuerpo
  es el de la tool (`server._role_params_for`, `server.py:4322-4334`).
- **Presupuesto de razonamiento**: `backend_params.to_body` (`backend_params.py:336-381`) suma
  `reasoning_budget_tokens` al `max_tokens` de la tool **solo** si el rol tiene
  `enable_thinking=true` y presupuesto; manda `reasoning_effort` en la raíz y
  `chat_template_kwargs.enable_thinking`. `_RoleParams.body_for` (`server.py:4258-4271`) lo aplica en
  **cada** llamada real (intento, reintento, trozo, map/reduce y respaldo), y apaga el
  razonamiento de esa llamada si no cabe en el contexto (`_reasoning_fits`, `:4273-4285`).
- **Respaldo**: los valores del rol se aplican igual al modelo de respaldo (`body_for(model, …)` no
  mira el modelo salvo para el contexto).
- **Respuesta con razonamiento**: `_post_chat` (`server.py:2545-2580`) devuelve solo
  `message.content`; `reasoning_content` se cuenta aparte (`_reasoning_chars_of`, `:2708`).
  `failures._classify_body` (`failures.py:182-203`): contenido vacío + `finish_reason=length` +
  razonamiento → `CONFIGURATION` («agotó `max_tokens` razonando», `mcp.error.max_tokens_reasoning`);
  **contenido vacío con `finish_reason=stop` y razonamiento → `None`, es decir éxito con texto
  vacío** (hueco: éxito silencioso).
- **`doctor`**: `_probe_role_models` (`checks.py:2063-2137`) avisa si el modelo de un rol de texto
  no lo sirve el backend; para `vision` propone la alternativa `MODEL_VISION_LIGHT`
  (`config.py:308`, precedente del SDD `vision-default-qwen36`). Para `code` no propone nada.
- **Huella y contexto**: `footprint.cmd_flags` (`footprint.py:107`) y
  `llamaswap_config.model_context_size` leen el `cmd` de llama-swap de forma genérica: no tienen
  nombres de modelo; el contexto de `code` sale del `--ctx-size` de la entrada. Control estático
  (`context_warnings`): `MAX_CHARS_CODE=20000`, `CHARS_PER_TOKEN=4` (`config.py:648`) y
  `CHUNK_MAX_TOKENS=2048` (`config.py:616`): 5 000 + 2 048 + 4 096 = 11 144 ≤ 16 384. Control por
  llamada (`_reasoning_fits`) con `REASONING_CONTEXT_MARGIN=2` (`config.py:653`): 20 000 caracteres
  → 10 000 + 700 + 4 096 = 14 796 más el sistema en `local_explain_code`; justo, pero cabe. **Sin
  config de llama-swap** el contexto es el estimado de 8 192 (`llamaswap_config.py:512`): el control
  apagaría el razonamiento en casi toda llamada (corrección de la revisión del plan → REQ-012).
- **`ALLOWED_MODELS`** (`config.py:309`) sale de los defectos: al cambiar `MODEL_CODE`,
  `qwen36-35b-a3b` saldría del conjunto y rompería `local_delegate(model=…)`, la afinidad de
  `local_translate` (`matrix.py:116`, `server.py:2941`) y las cadenas (`chains.py:151`) → REQ-013.
- **Respaldo hacia Inkling**: la cadena por defecto de `long` salta a `code` (`chains.py:47-51`), y
  `_role_params_for` devuelve `None` para un rol sin valores (`server.py:4322-4334`) → REQ-004.
- **Lentitud**: `_slowness_fields` (`server.py:1388-1445`) compara `tok_s` con la mediana **del
  propio modelo** (`pace.py`, ventana de 50): un modelo nuevo se calibra solo; no hay umbral de
  latencia fijo por rol que recalibrar. Inkling decodifica más rápido que Qwen (63–68 frente a 45–48
  tok/s).
- **Plazos**: `HTTP_TIMEOUT=180 s` (`config.py:82`); el peor caso medido (4 096 tokens de
  razonamiento + 700 de respuesta a ~63 tok/s) son ~76 s más la carga en frío.

## Evidencia del modelo (scratchpad de la sesión, 2026-11-29)

- `b12845-e-inkling.md`, P4: explicar código 10/11 (Inkling `minimal`) frente a 3/11 (Qwen); 38 s
  frente a 9 s por caso; razonamiento en código mínimo 433, mediana 2 156, máximo 4 096 (1 caso sin
  respuesta, con `max_tokens=4096` total y sin presupuesto); generar función 8/8 en los dos; JSON
  con schema 50/50; el razonamiento nunca se coló en `content`; resúmenes en español se pasan del
  límite (fuera de `mechanical` y `long`). La batería no mandó `temperature`: midió con el muestreo
  del servidor (1,0 / top_p 1,0 / top_k 0 / min_p 0).
- Recursos (`--load-mode none`): RSS 9,7 GB, pico de VRAM 13,0 GB con navegador.
- Flags medidos (`b2/config-9293.yaml`): `--fit off -ngl 99 -fa on --ctx-size 16384 -np 1 --jinja
  --load-mode none --reasoning-format deepseek --reasoning-effort minimal --temp 1.0 --top-p 1.0
  --top-k 0 --min-p 0.0`, con `--mmproj` (no hace falta para `code`).
- Sin probar: que llama-server respete `reasoning_budget_tokens` por petición y que la plantilla
  acepte `chat_template_kwargs.enable_thinking`.

## Impact map

| Area | Current responsibility | Expected impact | Evidence |
| --- | --- | --- | --- |
| `config.py` | defecto `MODEL_CODE` | defecto `inkling2-mini`; alternativa previa documentada | `config.py:300`, `:308` |
| `backend_params.py` | valores por rol (fichero < variable) | nueva fuente más baja: valores por **modelo** para modelos que razonan siempre | `:695-765` |
| `server.py` `_RoleParams` | aplica valores del rol a cada llamada | los valores de modelo solo a ese modelo (no al respaldo) | `:4240-4334` |
| `failures.py` | clasifica respuestas 200 inservibles | vacío + razonamiento con `stop` deja de ser éxito | `:182-203` |
| `checks.py` doctor | modelo de rol no servido | propone `qwen36-35b-a3b` para `code` si el backend lo sirve | `:2063-2137` |
| `cli.py`, `doctor.py`, `server.py` status, panel | pintan la fuente (`file`/`env`) | pintan la fuente `model` | `cli.py:582,600`, `doctor.py:89`, `server.py:11108`, `web/metrics.py:3861` |
| i18n es/en | textos de fuente | clave nueva `…source.model` | `resources/i18n/*/cli.json:20-21`, `panel.json:152-153` |
| llama-swap (fuera del repo) | catálogo de producción | entrada `inkling2-mini` | `D:\Projects\llms\llama-swap\config.yaml` |
| Docs | wiki Configuration, README, CHANGELOG, recetas | defecto y fuente nueva | `docs/wiki/Configuration.md` |

## Existing conventions

- Código y claves en inglés; textos de salida en es y en (i18n con paridad de claves).
- Precedente de cambio de defecto con remedio en `doctor`: SDD `vision-default-qwen36`.
- Avisos como códigos, nunca valores (`backend_params.Warning`).
- El repo mezcla LF y CRLF fichero a fichero: editar con la tool y comprobar `git diff --ignore-cr-at-eol --stat`.

## Dependencies and integrations

- llama.cpp b12845 (ya en producción) es requisito: b10909 no carga Inkling.
- llama-swap con `-watch-config`: recarga sola la entrada nueva.
- Sin dependencias nuevas de Python.

## Risks and unknowns

- Hecho: Inkling razona siempre; sin presupuesto sumado, 700 tokens no bastan.
- Supuesto a validar en vivo: `reasoning_budget_tokens` por petición respetado; si no, red con
  `--reasoning-budget 4096` en el `cmd`.
- Supuesto: con `thinking_allowed=False` (no cabe en contexto) se manda `enable_thinking:false`; si
  la plantilla de Inkling lo ignora, la llamada puede agotar `max_tokens` → error de configuración
  claro (no éxito silencioso).
- Latencia ~4× en `local_explain_code`; RAM: con 4 GB libres hoy, la prueba en vivo depende de que
  llama-swap descargue el modelo anterior (grupo `swap`).
- Usuarios con otro catálogo: el defecto nuevo no estará servido; `doctor` avisa y propone el
  anterior.
