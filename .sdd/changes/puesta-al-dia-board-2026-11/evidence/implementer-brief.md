# Reglas comunes para los implementadores de puesta-al-dia-board-2026-11

Lee esto, tu tarea `T<n>` en `plan.md` (con sus `REQ-NNN` en `spec.md`) y la sección «Restricciones» de `plan.md`.
No leas otros SDD ni el `CLAUDE.md` global: lo que te aplica está aquí.

## Antes de empezar

1. Carga las tools locales: `ToolSearch("select:mcp__local-delegate__local_summarize,mcp__local-delegate__local_extract,mcp__local-delegate__local_lint_summary,mcp__local-delegate__local_explain_code,mcp__local-delegate__local_commit_msg")`.
2. Decide qué pasos pasan por ellas: localizar en ficheros grandes con `local_extract` (`path` y un campo `…_con_lineas`) y leer solo ese rango con `offset`/`limit`; salida larga de tests volcada a fichero y resumida con `local_lint_summary(path=…)`. **Nunca** `local_explain_code` sobre `src/local_delegate/server.py` entero: localiza con `grep -n`.
3. Las pruebas reales contra el backend NO las haces tú (las hace la sesión principal con el daemon). Tus tests no llaman al backend real. Si alguno escribe en el log de uso, usa `LOCAL_DELEGATE_LOG` apuntando a un temporal.

## Mientras trabajas

- Solo tocas los ficheros que tu tarea lista. Si necesitas otro, para y dilo en la entrega (desvío).
- Código, nombres, campos JSON y opciones en **inglés**; solo los textos de salida al usuario en español (y en inglés donde ya hay bilingüe).
- Comandos pesados (pytest, `uv build`, `uv tool install`, `ruff` sobre todo el repo) **siempre** con `bash ~/.claude/scripts/pesado.sh <comando>`, de uno en uno. pytest con `-n 2` como mucho.
- Ojo con LF/CRLF: el repo los mezcla fichero a fichero. Respeta el final de línea de cada fichero (`git ls-files --eol <f>`); no uses `write_text` de Python sobre ficheros existentes sin `newline=` explícito.
- Un fix no rompe otra cosa: los tests existentes siguen verdes; si uno cambia, explica por qué en la entrega.
- Nada solo-para-el-desarrollador dentro de `src/`: eso va en `scripts/`.
- Secretos: nunca en claro; nada de tokens literales en comandos.
- Dependencias nuevas: prohibidas salvo que la tarea lo diga; si hiciera falta una, para y dilo.
- No edites `CHANGELOG.md`, `state.json` ni `plan.md` (los cambia la sesión principal).

## Al terminar

1. Corre los tests de tu tarea y `bash ~/.claude/scripts/pesado.sh uv run ruff check <tus ficheros>` + `ruff format --check`.
2. Commit en la rama actual (`chore/puesta-al-dia-0-57-0`), **solo con tus ficheros**: `git add <ficheros>` explícitos (nunca `-A` ni `.`), y `git commit` con mensaje convencional en español que empiece por el tipo y cite la tarea y su issue o tarjeta, p. ej. `fix(extract): avisar de valores ambiguos (T9, #735, #736)`. Sin línea `Co-Authored-By`. Los commits se firman solos; no uses `--no-verify` ni `--no-gpg-sign`. Si el hook de pre-commit falla, arregla y vuelve a intentar. No hagas push.
3. Si el hook de pre-commit falla **solo** por ficheros sin commitear de otro agente (sus tests o su código a medias), no los toques ni los stashees: haz el commit desde un worktree temporal en el scratchpad basado en `HEAD` (`git worktree add <scratch>/wt-<tarea> HEAD`), copia allí tus ficheros, commitea, vuelve al checkout principal, comprueba que `git rev-parse HEAD` del checkout principal sigue siendo el padre de tu commit (si otro agente commiteó entretanto, en el worktree haz `git rebase <ese HEAD>` y repite la comprobación), mueve la rama a tu commit con `git reset --soft <hash>` sin tocar el árbol (y comprueba con `git status` que los cambios de los demás siguen) y borra el worktree. Si falla por tus ficheros, arréglalos.
4. Si otro agente trabaja en paralelo y `git commit` choca con su `index.lock`, espera unos segundos y reintenta (tope: 5 intentos).
4. Comprueba que no dejas shells, servidores ni esperas abiertos.
5. Entrega en 10 líneas: hash del commit, qué REQ quedan cumplidos y cómo se verificó, desvíos, lo que queda para la prueba en vivo, llamadas `local_*` hechas («0» exige motivo) y confirmación de cero procesos abiertos.
