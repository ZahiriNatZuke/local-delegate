# Revisión final adversarial T37: integración (instalación, doctor, CLI, hooks, mod, setup, scripts)

- Juez: t37-juez-b (solo lectura, sin backend, sin config real).
- Rama `chore/puesta-al-dia-0-57-0` (PR #742), diff `origin/main...HEAD` fuera de las tools de texto.
- Fecha: 2026-12-01 01:10 (hora de Uruguay).

## Recuento

| Gravedad | Confirmados |
|---|---|
| Alta | 1 |
| Media | 0 |
| Baja | 2 |

Dudosos aparte: 3.

## Confirmados

### 1. `setup --local` con 8 o 12 GB deja los roles `long`, `code` y `vision` apuntando a modelos que su llama-swap no sirve

- Gravedad: **alta** (el camino de instalación guiada para GPUs pequeñas no termina nunca y deja tools rotas o en respaldo).
- Dónde: `src/local_delegate/resources/setup/profiles.json:119-150` (perfiles `8` y `12`) frente a
  `src/local_delegate/config.py:479,485,492` (por defecto: `qwen38-27b`, `inkling2-mini`,
  `qwen36-35b-a3b-vision`); `src/local_delegate/setup.py:461-559` (`run_local`) y `:808-862` (`run_join`)
  no escriben ninguna `LOCAL_DELEGATE_MODEL_*`; `install` tampoco (`install.py` no las toca).
- Camino: `setup --local` en una GPU de 8 o 12 GB → `write_swap_config` solo mete `gemma3-4b`
  (8) o `gemma3-4b` + `gemma4-12b` (12) → `install` registra el MCP sin variables de modelo → el
  daemon usa los defectos de `config.py` → el check `service.role_models` avisa (`checks.py:2200-2240`)
  → `doctor` sale con 1 ante cualquier aviso (`doctor.py:211-222`) → el paso `doctor` de `run_local`
  lanza `SetupError` (`setup.py:507-511,539`) y `setup` termina en «falló: doctor» sin llegar a la
  llamada real. Si el usuario ignora el fallo, `local_summarize` largo, `local_explain_code`/código y
  `local_describe_image` piden modelos inexistentes (solo queda lo que rescate la cadena de respaldo
  `loaded`). `setup --join` contra un servidor de 8/12 GB tiene el mismo hueco: el cliente no sabe
  el perfil del servidor.
- Cómo lo comprobé: con `PYTHONPATH=src`, HOME simulado en el scratchpad y sin variables
  `LOCAL_DELEGATE_MODEL_*`, generé con `setup.write_swap_config` la config de los perfiles 8 y 12 en
  un temporal y crucé sus modelos con `checks.role_models()` y `checks._is_served`:
  - 8 → servidos `['gemma3-4b']`; sin servir `long: qwen38-27b`, `code: inkling2-mini`, `vision: qwen36-35b-a3b-vision`.
  - 12 → servidos `['gemma3-4b', 'gemma4-12b']`; sin servir los mismos tres.
  - 16, 24 y 48 → ninguno sin servir.
  `setup.py` es nuevo en esta rama (no existe en `origin/main`), así que no es heredado.
- Arreglo propuesto: que `run_local` (y `setup --serve` al imprimir la orden de `--join`) pase el
  modelo de cada rol del perfil a `install` (p. ej. `install --model-long gemma4-12b ...` o las
  `LOCAL_DELEGATE_MODEL_*` en la entrada del MCP/daemon), o que la config de llama-swap del perfil
  declare `aliases` con los ids por defecto (`qwen38-27b` → `gemma4-12b`, etc.; `doctor` ya cuenta
  alias listados). Un test que, para cada perfil, compruebe que todo rol no opcional de
  `checks.role_models()` queda servido tras `setup` lo ataría. Vision en 8/12 es opcional para
  `doctor`, pero conviene decirlo en la salida de `setup`.

### 2. La wiki en inglés dice «thirty-nine» checks y `doctor` tiene 43

- Gravedad: baja (documentación de la release desfasada en un idioma; la española sí dice 43).
- Dónde: `docs/wiki/Integration-install.en.md:266` y `:543` («thirty-nine») frente a
  `docs/wiki/Integration-install.md:372,742` («cuarenta y tres») y `len(checks.CHECKS) == 43`
  (`tests/test_checks.py:118`).
- Camino: la release toca README, CHANGELOG y wiki; `check_bilingual_docs.py` solo mira que existan
  las dos páginas, no que digan lo mismo. `test_the_docstring_states_how_many_checks_there_really_are`
  solo vigila `checks.py`.
- Cómo lo comprobé: `grep` de los números en las dos páginas y el recuento del registro en el
  proceso (`len(checks.CHECKS)` = 43, con `codex.cli_sandbox` dentro).
- Arreglo propuesto: poner «forty-three» en las dos líneas y extender el test del recuento a las
  dos páginas de la wiki (frase en español y en inglés).

### 3. El CI sigue con `check_bilingual_docs.py --warn-only` aunque T34 ya está hecho

- Gravedad: baja (una regresión de la doc bilingüe pasa el CI y solo la para `release.py`).
- Dónde: `.github/workflows/ci.yml:65-69` («Informativo hasta que existan los dos idiomas; T34 lo
  pasa a estricto quitando la opción»); T34 está en el commit `bc59073c` (README.md inglés +
  README.es.md), pero la casilla de `plan.md:338` sigue sin marcar y el flag sigue puesto.
- Cómo lo comprobé: el chequeo estricto (sin `--warn-only`) ya da «Documentación bilingüe: OK» y
  sale con 0 en este árbol, así que quitar la opción no rompe nada hoy; `scripts/release.py`
  (`_bilingual_docs_failures`) sí lo corre estricto.
- Arreglo propuesto: quitar `--warn-only` del paso de `ci.yml` (sigue siendo un paso del job `lint`,
  no cambia `EXPECTED_JOBS`) y marcar T34 en el plan.

## Dudosos (sin camino comprobado)

- **Perfil 24 con menos contexto que el 16 en `long`**: `profiles.json:161` da `ctx_size` 38400 al
  perfil 16 y `:188` 32768 al 24 (más VRAM, menos contexto). El 16 se alineó con la PC del autor en
  `cfb63855`; el 24 no se tocó. No es un fallo de por sí (32768 cabe), pero parece un descuido.
- **`setup --local` se corta en el paso `doctor` por cualquier aviso**, no solo por el del punto 1:
  `doctor` sale con 1 ante cualquier `warn`/`missing` (`doctor.py:213-222`) y en una máquina recién
  instalada puede haber avisos ajenos al backend (p. ej. el latido del mod antes de abrir una sesión).
  No lo comprobé en una instalación limpia.
- **`MacKeychain.write` usa `security -i`** (`credential_store.py:290-301`): en modo interactivo
  `security` puede salir con 0 aunque falle la orden; `run_join` lo cubre releyendo el valor
  (`setup.py:849`), pero otros llamadores de `credential_store.write` podrían no hacerlo. Sin Mac para
  comprobarlo.

## Revisado sin hallazgos

- Paridad i18n es/en (CLI, doctor, install, mcp, panel, setup, tools y el mod): mismas claves (2538)
  y mismos marcadores `{x}`; las claves literales de `t()` existen todas (las dos que no son prefijos
  dinámicos de `cli.py:855,895`).
- `codex.cli_sandbox`: `unknown` sin Codex, `ok` informativo en Windows y fuera; recuento 43 atado por tests.
- Panel de Desktop del mod (`desktop-panel.js`): el temporizador se rearma tras un primer fallo
  (`finally`), no se duplica (`dpanelArm` compara periodo), no se reentra (`view.reading`), y el
  interruptor `on/off` es global (fichero único de `switch.py`), así que el `cwd` del proceso no importa.
- `release.py`: `_run` acepta `env`; la puerta de `profiles.json` apunta a un test que existe;
  `_ignored_in_package` no encuentra nada en este árbol; `README.md` (inglés) es el `readme` de
  PyPI y sus imágenes van por URL absoluta, así que excluir `docs/assets`/`docs/launch` del sdist no
  rompe la página.
- Hooks nuevos (`subagent_nudge`, `subagent_stop`) registrados igual en `hooks.json` del plugin,
  `hook_entry.py` e `install.py`; salen con 0 ante entrada rota.
- `typecheck.yml`: informativo (`exit 0`), línea base leída de `evidence/typecheck-once.md` (15).
- Scripts nuevos: shebang y bit ejecutable coherentes en todos los `.py` tocados.

## Llamadas `local_*`

- `local_extract` ×2 (`setup.py` y `credential_store.py`, `funciones_con_lineas`, resueltas por
  programa, sin fallos).
- `local_summarize` ×0: los ficheros que leí los localicé por rango o con `grep`.
