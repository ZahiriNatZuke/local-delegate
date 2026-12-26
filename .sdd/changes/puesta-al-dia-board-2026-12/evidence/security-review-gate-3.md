# Tercera revisión de seguridad de la puerta: las vías cerradas en `f1a4cda0`

2026-12-25. Agente `personal-security-reviewer`, contexto limpio, solo lectura (sin ejecutar nada). Revisó
el arreglo de las cinco vías (`f1a4cda0`). Veredicto: los casos de los tests aguantan, pero quedan caminos
cortos. `D` es la carpeta de datos y `team` el nombre de la extensión.

## Hallazgos y decisión

| N.º | Hallazgo | Ataque de ejemplo | Decisión |
| --- | --- | --- | --- |
| 1 | Un alias dentro de `D` esquiva el estado protegido: `below_data_folder` devuelve en cuanto acierta con la ruta escrita y no mira la real (`read_switch.py`) | `ln -s D/team D/other` y `Write D/other/audit.jsonl`; en Windows `mklink /J D\other D\team` | Arreglar: se miran los descensos de la ruta escrita **y** de la real, y niega si cualquiera está protegido |
| 2 | Nombres cortos 8.3 de Windows | `Remove-Item D\POLICY~1`, `Set-Content D\TEAM~1.TOM …` | El mismo arreglo que el 1 |
| 3 | Superar un tope deja pasar el borrado de la carpeta: el `except` solo pregunta `may_be_config` | `cat {a,b}×8.txt; rm -rf D` | Arreglar: con la puerta en uso, una orden que no se pudo analizar entera se niega siempre |
| 4 | Superar un tope pierde rutas que nunca se analizan | `eval eval eval eval eval eval true; bash -c 'rm -f D/team.toml'`; `rm -f D/{team.toml,{a,b}×8}` | El mismo arreglo que el 3 |
| 5 | Borrar o mover `D` con formas sin toque `move` | `Get-ChildItem D \| Remove-Item -Recurse`, `echo D \| xargs rm -rf`, `find D -delete`, `robocopy D E /MOVE`, `rsync --remove-source-files`, `tar --remove-files`, `[IO.Directory]::Delete('D',$true)`, `for d in D; do rm -rf "$d"; done`, `cmd /c "rd/s/q D"`, `git clean -fdx D` | Arreglar: todo toque que no sea de lectura sobre la propia `D` se niega (salvo crearla); para una carpeta superior, cuando lo que quita toma su objetivo de otro sitio que sus operandos (tubería, `xargs`, `find`, bucle, función) o es un programa que mueve o borra |
| 6 | Otro servidor MCP mueve o borra la carpeta: `_mcp` nunca da `move` | `mcp__filesystem__move_file {"source":"D",…}` | Arreglar: toque `move` si el nombre de la tool contiene `move`, `rename`, `delete`, `remove` o `trash` |
| 7 | Copiar o extraer encima de la carpeta sustituye el estado | `cp -r /tmp/local-delegate ~/.local/share/`, `cp -rT /tmp/x D`, `rsync -a /tmp/x/ D/`, `tar -xf x.tar -C D`, `unzip -o x.zip -d D` | Arreglar: el destino real de una copia a carpeta es `destino/<nombre del origen>`; escribir sobre `D` se niega (hallazgo 5) |
| 8 | `git` escribe ficheros con órdenes tenidas por inofensivas | `git log --format=… --output=D/team.toml`, `git diff --output=…`, `git config --file D/team.toml …`, `git clone /tmp/x D/team` | Arreglar: `--output`, `-o`, `--file`, `-f` y los operandos de `clone`, `init` y `worktree` son escrituras |
| 9 | Enlace y escritura en la misma orden | `ln -s D /tmp/l && rm -rf /tmp/l/team`; `mklink /J`; `subst X: D` | Arreglar: con la puerta en uso se niega un enlace cuyo origen sea `D`, una superior o el estado; `subst` igual |
| 10 | Cambios de carpeta que no se siguen | `cd && rm -rf .local/share/local-delegate`; `env -C D rm -rf team`; `sudo -D D rm -f team.toml` | Arreglar: `cd` vacío es `~`; `-C`, `--chdir` y `-D` cambian la carpeta |
| 11 | Órdenes que llegan al intérprete por otra puerta | `echo 'rm -f D/team.toml' \| bash`; `"…" \| iex`; `bash -c -- '…'`; `cmd /c"del …"`; `pwsh -EncodedCommand …` | Arreglar: el texto que va por tubería a un intérprete se analiza como orden; se salta `--`; `/c` y `/r` pegados; `-EncodedCommand` se niega con la puerta en uso |
| 12 | Carrera en `local_boilerplate`: la ruta se valida antes de una inferencia larga y se abre después | `local_boilerplate(target="/tmp/a.toml")` y, mientras, `ln -s D/team.toml /tmp/a.toml` | Arreglar: repetir las comprobaciones justo antes de abrir |
| 13 | Variables de entorno conocidas: la forma más natural de escribir la ruta no da toque | `Remove-Item -Recurse $env:LOCALAPPDATA\local-delegate`, `rm "$HOME/.local/share/local-delegate/policy-required"`, `%LOCALAPPDATA%` | Arreglar: expandir `HOME`, `USERPROFILE`, `LOCALAPPDATA`, `APPDATA`, `XDG_DATA_HOME` y `LOCAL_DELEGATE_LOG_DIR` en las formas `$X`, `${X}`, `$env:X` y `%X%` |
| 14 | Carpeta de datos configurada a través de un enlace: solo se sube por la ruta real | `LOCAL_DELEGATE_LOG_DIR=/a/link/log`, `mv /a /c` | Arreglar: subir también por la ruta escrita |

Probables (sin ejecutar), también a arreglar: `wsl rm -rf /mnt/c/…` (y `/proc/cygdrive/c/…`) no se traduce a
`C:\`; `cmd /r` equivale a `/c`; `D::$INDEX_ALLOCATION\team.toml` corta la ruta en `::$`; `Set-Content
\\?\C:\…\team.toml` cuando el fichero no existe (el `?` se toma por comodín).

Bloqueos de más, a arreglar: con la sesión en la carpeta personal, `cd C:\tmp\build; Remove-Item *` se
niega porque el comodín se busca también en la carpeta inicial; el coste de subir con `stat` por cada toque
(guardar el `stat` por carpeta durante la llamada y mirar antes si la puerta está en uso).

De la revisión final de regresiones, para la puerta: sin ninguna política en uso, la puerta niega si se
agota su plazo de 10 s y cuenta «acceso denegado» en una carpeta superior como «hay política». A arreglar:
quien no tiene extensión ni marca no debe ver un bloqueo nuevo.

## Límites que se quedan documentados (no se arreglan)

- Un programa propio (`python -c`, un script) que mueva, borre o escriba esos ficheros.
- Un enlace duro a uno de esos ficheros.
- La puerta analiza órdenes; no es un aislamiento del sistema. Lo que la delata si alguien la esquiva es el
  servidor de equipos, que sigue la cadena de auditoría de cada máquina.

## Lo que aguanta (según la revisión)

`rm`, `rmdir`, `mv`, `Remove-Item`, `Rename-Item`, `Move-Item`, `ren`, `rd /s /q`, `move` y sus alias con la
ruta literal, también tras `sudo`, `timeout`, `bash -c`, `cmd /c` y `powershell -c`; `rm -rf D/*` por debajo
del tope; `~/…`; rutas relativas tras `cd <carpeta>`; mayúsculas, barra y punto finales, `\\?\` y el recurso
administrativo en `Write` y `Edit`; `team.toml::$DATA`; rutas que no existen; enlaces de carpeta fuera de
`D`; `_validate_target` (orden correcto, salvo 12); `local_job` y el volcado de trozos no escriben donde diga
el asistente.

## Resultado de los arreglos (2026-12-25)

Arreglados los 14, los probables, los bloqueos de más y el de «quien no usa políticas», por clases y no
orden a orden:

- **Dos rutas:** `read_switch.ways_from_data_folder` da los descensos de la ruta escrita y de la real;
  `extensions.is_extension_state` e `is_protected_config` los miran todos (1, 2, 14).
- **Lo no analizado se niega con la puerta en uso**, salvo que lo que falte sea solo lectura
  (`policy_gate._unread`; 3 y 4). El «salvo» sale de los tests que ya había: `cat many/*.txt` por encima
  del tope debe seguir pasando.
- **La carpeta de datos no recibe toques que no sean de lectura**, y un objetivo que la orden toma de otro
  sitio se rellena con las palabras de la orden (`policy_paths.Analysis.hole/settle/elsewhere`; 5, 7, 9).
- `_mcp` da el toque `move` por el nombre de la tool (6); `git_files` y `git_creates` (8); `wrapper_options`
  y `cd` vacío (10); el texto que llega a un intérprete por tubería se analiza, y el que otro programa
  transforma antes (`base64 -d | bash`) o llega codificado se niega (11); `_expanded` resuelve las variables
  del sistema (13).
- **Hallazgo 12** (`server._refuse_guarded_target`): la pregunta se repite justo antes de abrir el fichero.
- **Quien no usa políticas:** sin evaluador ni marca, ni un plazo agotado ni una carpeta que no se puede
  mirar niegan nada.

Tests en `tests/test_policy_gate_escapes.py` (cada uno con su control sobre una carpeta vecina) y
`tests/test_boilerplate_target_checks.py`. Mutantes: 38 de 38 detectados en la puerta, más el del
hallazgo 12. Latencia de la puerta sin política en uso (mediana de 20, antes → ahora): `Read` 5,2 → 6,2 ms;
`Write` 25,4 → 27,1 ms; Bash corta 42,9 → 38,1 ms; Bash de 120 órdenes 368 → 190 ms.

Sin arreglar, documentado como límite: extraer un archivo comprimido en una carpeta superior a la de datos
(no se sabe qué lleva sin abrirlo). Bloqueos de más que quedan con la puerta en uso: `find . -delete` desde
la carpeta personal, `cp x <carpeta de datos>/`, y una orden que nombra una carpeta superior en un tramo y
quita por tubería en otro.
