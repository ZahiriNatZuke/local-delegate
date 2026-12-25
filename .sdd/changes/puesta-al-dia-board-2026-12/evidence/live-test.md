# Prueba en vivo del núcleo con la edición para equipos (T33)

2026-12-25, de 19:10 a 19:27 (hora de Uruguay), en esta PC. Núcleo en `f1a4cda0` (esta rama) y
`local-delegate-team` en `2c84491` (su `main`), los dos construidos como rueda e instalados como
herramienta de `uv` en una carpeta propia (`UV_TOOL_DIR` y `UV_TOOL_BIN_DIR` temporales). La instalación
real (`0.57.6`) no se tocó. Las llamadas al daemon real quedaron dentro de la ventana de pruebas
`w-20261225T222117Z`.

## Montaje

| Pieza | Dónde | Notas |
| --- | --- | --- |
| Servidor de equipos | `127.0.0.1:19494`, carpeta de datos propia, rol `server` | El mismo `local-delegate serve` |
| Sustituto de Caddy | `127.0.0.1:19500` | Un proxy de 60 líneas: `/v1/*` va al backend real (llama-swap) después de que el servidor acepte el token del que llama; el resto, al servidor. Recibe la clave del backend de una copia recortada del lanzador del daemon; nunca se imprime |
| Daemon cliente | `127.0.0.1:19595`, carpeta de datos propia, rol `client` | Habla con el backend real a través del proxy, con el token de equipo |
| Carpeta de usuario | temporal, con `.claude` y `.codex` vacíos | `join` se llamó con esa carpeta; sin variables de perfil redirigidas |

## Resultados

| Escenario | Resultado |
| --- | --- |
| Token de usuario: `/team/auth/check` sin token y con token | 401 y 200 |
| Permisos por tipo: panel con token `user` y con el de administrador | 403 y 200 |
| Backend a través del proxy, sin token y con token de equipo | 401 y 200 |
| `join` sin ningún cliente instalado | Falla sin cambiar nada («there is no client … nothing was changed») |
| `join` desde un entorno que no es herramienta de `uv` | Falla sin cambiar nada: no hay intérprete estable para registrar la puerta |
| `join` desde la instalación de herramienta | Correcto: estado en `team/join.json`, rol en `team.toml`, marca `policy-required`, token en el almacén del sistema por el origen del servidor, puerta registrada en Claude Code (4 entradas `PreToolUse`) y en Codex (aviso de que falta aprobar el hook) |
| Puerta, `Read` de un fichero bloqueado y de una extensión bloqueada (`enforce`) | Negado, con la regla y el fichero de política |
| Puerta, `Read` de un fichero corriente | Permitido |
| Puerta, `Read` de un fichero `local_only` | Negado: solo con un modelo local |
| Puerta, `Read` de un fichero bloqueado en `report` | Permitido y anotado |
| Puerta, `Bash cat` de un fichero bloqueado; `ls` corriente | Negado; permitido |
| Puerta de Codex (`codex-tool-guard`), `cat` de un fichero bloqueado | Negado |
| Puerta, `Edit` del fichero de política | Negado |
| Puerta, `Write`/`Edit` del registro de auditoría y de `team.toml`, también con ruta `\\?\` | Negado |
| Puerta, `Read` de `team.toml` | Permitido |
| Puerta, `mv` de la carpeta de datos, `Remove-Item` de una carpeta superior, `rm` de la marca | Negado los tres |
| `team policy check` de un fichero bloqueado, corriente, `local_only` y bloqueado en `report` | Salida 2, 0, 0 y 0 |
| `local_summarize` de un fichero bloqueado | Error con la regla; no se lee |
| `local_summarize` de un fichero `local_only` sin backend declarado como propio | Error que explica cómo declararlo |
| El mismo, con `LOCAL_DELEGATE_BACKEND_KIND=llama-swap` (lo que escribe `join`) | Resumen correcto |
| `local_summarize` de un fichero bloqueado en `report` | Resumen correcto, anotado |
| `local_boilerplate` con destino en el registro de auditoría, en `team.toml` y en un fichero nuevo bajo `team/` | Negado los tres |
| `local_boilerplate` con destino en el proyecto | Escrito |
| Recogida: lo que ve el servidor | 8 delegaciones y 50 filas de auditoría de una máquina, cadena seguida, sin problemas |
| `team audit verify`, sin ancla y con ancla | Correcto (50 filas); sin ancla avisa de lo que no prueba |
| Registro cortado a mano (5 filas menos) | Falla: más corto que lo ya enviado |
| Una fila cambiada a mano | Falla: fila alterada, con su línea |
| Registro borrado a mano | Falla: no está y ya se habían enviado filas |
| Registro restaurado | Correcto |

El panel del servidor, en claro y en oscuro, está capturado en la evidencia del repo de equipos
(`evidence/team-panel-light.png` y `team-panel-dark.png`), con el aviso de auditoría a la vista.

## Repro del bucle de líneas repetidas (issue #807)

Entrada: la salida de `git log --reverse --format='%h %s%n%b'` de esta rama (128 líneas, 6647 caracteres),
con `max_words=600` y el mismo `focus` del issue.

| Dónde | Llamadas | Resultado |
| --- | --- | --- |
| Daemon aislado con esta rama | 3 | 730, 831 y 798 palabras; 19 o 20 líneas; ninguna línea repetida; sin aviso de truncado |
| Daemon real, 0.57.6 | 1 | Resumen normal, sin bucle |

El bucle **no se reprodujo en vivo**, ni con la versión que lo sufrió ni con esta: depende de lo que
genere el modelo en esa llamada. Lo que prueba el arreglo son los tests de `tests/test_output_loop.py`,
que le dan a cada tool de texto una respuesta en bucle de un backend simulado y exigen el reintento con
penalización, el recorte y el aviso. En vivo queda comprobado que el arreglo no estropea un resumen
normal.

## Al terminar

- Los tres procesos parados por su id; los puertos 19494, 19500 y 19595, libres.
- La entrada del almacén del sistema creada por `join`, borrada.
- Perfil real: `settings.json`, `CLAUDE.md` y la configuración de Codex, idénticos antes y después. El
  `~/.claude.json` lo reescribe Claude Code mientras la sesión está abierta; su entrada `local-delegate`
  sigue siendo la HTTP de `127.0.0.1:9393` y sus servidores MCP coinciden con los de las copias de
  respaldo.
- Daemon real: sigue en la 0.57.6 y respondió a `local_summarize` durante la prueba.

## Sin comprobar

- Claude Code y Codex reales llamando a la puerta: se llamó al mismo ejecutable y con el mismo JSON que
  ellos, no desde una sesión suya (las mediciones con perfiles limpios están aplazadas).
- Caddy de verdad delante del backend con `forward_auth`: aquí lo sustituyó el proxy. La configuración
  de Caddy se validó aparte, en el repo de equipos.
- macOS y Linux como cliente.

## Repetición tras la tercera revisión de la puerta (2026-12-25, 20:40)

Con el núcleo en `94c10696`, instalado otra vez como herramienta en la carpeta aislada y sobre el mismo
cliente unido:

- Los 15 casos de la puerta de la tabla de arriba, `team policy check` y `team audit verify` (66 filas):
  mismo resultado.
- 19 órdenes de los hallazgos de la tercera revisión, **negadas las 19**: escribir a través de una unión
  creada dentro de la carpeta de datos, tubería hacia `Remove-Item`, `xargs rm`, `find -delete`,
  `robocopy /MOVE`, bucle `for`, `cp -rT` y `tar -x` sobre la carpeta de datos, `git log --output` y
  `git config --file` sobre `team.toml`, enlace y borrado en la misma orden, `env -C`, `echo … | bash`,
  `-EncodedCommand`, una orden que supera un tope seguida de `rm -rf`, `eval` anidado, un `move_file` de
  otro servidor MCP, una redirección sobre `team.toml` y `Set-Content` sobre la marca.
- 10 órdenes corrientes, **permitidas las 10**: leer `team.toml`, listar la carpeta de datos y, dentro del
  proyecto, `rm -rf build`, `find -delete`, `xargs rm`, `cp -r`, `git clean -fdx`, `tar -x`, tubería hacia
  `Remove-Item` y un `move_file` de otro servidor MCP.
- Una lectura que supera un tope (`cat {a,b}…{a,b}.txt`, 256 nombres) se niega en este proyecto porque
  tiene una política en `enforce`: no se puede saber si alguno de esos nombres está bloqueado. Es el
  comportamiento que ya había.
