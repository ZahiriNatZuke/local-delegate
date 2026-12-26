# Reglas comunes para los implementadores de puesta-al-dia-board-2026-12

Lee esto, tus tareas `T<n>` en `plan.md` (con sus `REQ-NNN` en `spec.md`) y, si tu tarea toca el contrato de
extensiones, la sección «Contrato de extensiones» de `plan.md`. Los hechos de partida con `fichero:línea`
están en `research.md`. No leas otros SDD ni el `CLAUDE.md` global: lo que te aplica está aquí.

## Antes de empezar

1. Carga las tools locales:
   `ToolSearch("select:mcp__local-delegate__local_summarize,mcp__local-delegate__local_extract,mcp__local-delegate__local_lint_summary,mcp__local-delegate__local_explain_code")`.
2. Para localizar en un fichero de más de ~200 líneas: `local_extract(path=…, fields=["functions_with_lines"])` y
   lee solo el rango con `offset`/`limit`. **Nunca** `local_explain_code` sobre `src/local_delegate/server.py`,
   `install.py` ni `checks.py` enteros: ahí localiza con `grep -n`. Salida larga de tests: vuélcala a un fichero
   y resúmela con `local_lint_summary(path=…)`. Si una tool devuelve `[local-delegate error]`, anótalo en la
   entrega (tool, hora, texto exacto) y sigue leyendo por rangos.
3. Tus tests no llaman al backend real ni lanzan `claude`. Si alguno escribe en el log de uso, usa
   `LOCAL_DELEGATE_LOG_DIR` apuntando a un temporal.

## Tu worktree

Nunca trabajes en `D:\Projects\local-delegate` directamente (la sesión principal integra ahí):

```bash
S="C:/Users/Yohan/AppData/Local/Temp/claude/s/364367694518/scratchpad"
cd /d/Projects/local-delegate && git worktree add "$S/wt-<clave>" -b wt/<clave> chore/puesta-al-dia-2026-12
cd "$S/wt-<clave>"
```

- Python: el `.venv` del checkout principal con `PYTHONPATH=src`, para que importe TU código:
  `PYTHONPATH=src /d/Projects/local-delegate/.venv/Scripts/python.exe -m pytest …`. No crees otro `.venv` ni
  corras `uv sync` en el worktree.
- `ruff`: `/d/Projects/local-delegate/.venv/Scripts/ruff.exe`.
- Lo pesado (pytest, `ruff` sobre todo el repo, builds) **siempre** con `bash ~/.claude/scripts/turnstile.sh <comando>`,
  de uno en uno; pytest con `-n 2` como mucho y solo sobre los ficheros de test de tu tarea. La suite completa
  la corre la sesión principal.
- Todo en primer plano: no lances subagentes ni dejes shells, servidores o esperas en segundo plano.

## Mientras trabajas

- Solo tocas los ficheros que tu tarea lista. Si necesitas otro, dilo en la entrega como desvío.
- Código, nombres, campos JSON, opciones y comentarios en **inglés**; los textos de salida al usuario van por
  i18n en español e inglés (`src/local_delegate/resources/i18n/{es,en}/`).
- LF/CRLF: el repo los mezcla fichero a fichero. Respeta el de cada fichero (`git ls-files --eol <f>` antes y
  después); usa la tool Edit, no scripts que reescriban el fichero.
- Un arreglo no rompe otra cosa: los tests existentes siguen verdes; si uno cambia, explica por qué.
- Cada test nuevo lleva su control positivo: comprueba que falla sin tu cambio (o con el mutante) y dilo.
- El guardián de nombres (`tests/test_detect_spanish_names.py`) rechaza palabras que no conoce: córrelo.
- Nada solo-para-el-desarrollador dentro de `src/`: eso va en `scripts/`.
- Secretos: nunca en claro ni literales en comandos. Dependencias nuevas: prohibidas salvo que la tarea lo diga.
- Entradas no confiables se validan en el borde; sin expresiones regulares con retroceso catastrófico.
- No edites `CHANGELOG.md`, `state.json`, `plan.md` ni `spec.md` (los cambia la sesión principal).

## Al terminar cada tarea

1. Tests de la tarea + `ruff check` y `ruff format --check` sobre tus ficheros.
2. Un commit por tarea en tu rama `wt/<clave>`, solo con tus ficheros (`git add <rutas>` explícitas, nunca `-A`
   ni `.`): `git commit -m "<tipo>(<ámbito>): <qué> (T<n>)" -- <rutas>`, mensaje en español. Sin línea
   `Co-Authored-By`. Los commits se firman solos; no uses `--no-verify` ni `--no-gpg-sign`. No hagas push.
3. Entrega (10 líneas como mucho por tarea): rama y hash, qué REQ quedan cumplidos y cómo se verificó (con el
   control positivo), desvíos, lo que queda para la prueba en vivo, llamadas `local_*` hechas («0» exige
   motivo) y confirmación de cero procesos abiertos.
