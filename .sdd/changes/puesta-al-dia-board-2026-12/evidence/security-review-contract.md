# Revisión de seguridad del contrato de extensiones (T11)

Revisión con contexto limpio y solo lectura (agente `personal-security-reviewer`, 2026-12-24) sobre la rama
`chore/puesta-al-dia-2026-12` en `649952a4`. Todo sale de leer el código: «confirmado» significa camino
seguido entero en el código, no reproducido en vivo.

**Resultado:** el puerto HTTP, las guardas y los sumideros cumplen lo que prometen. Los fallos abiertos están
en la puerta de los clientes (sobre todo el shell), en la decisión de «backend propio» y en lo que pasa
cuando la propia puerta se cae. 11 hallazgos: 3 altos, 7 medios y 1 bajo. Se arreglan en T37.

## Hallazgos

| N.º | Gravedad | Título | Dónde | Arreglo acordado |
| --- | --- | --- | --- | --- |
| 1 | Alta | Copiar o mover una política hacia una carpeta la reemplaza sin que la puerta lo vea (`cp x/.local-delegate-policy.toml /repo/`, `mv`, `cp -t`, `Copy-Item -Destination`) | `resources/hooks/read_classifier.py:831-836`, `policy_gate.py:177` | Si el destino es una carpeta o acaba en barra, contar `destino/nombre-del-origen` como escritura; `-t` y `--target-directory` son destino |
| 2 | Alta | Las redirecciones `2>`, `2>>` y `>|` vacían la política sin ser vistas | `read_classifier.py:288-292`, `:873-877` | El operando de toda redirección de salida cuenta como escritura |
| 3 | Alta | `local_only` acepta cualquier proxy en loopback que nadie haya declarado (y nombres sin punto, `.internal`, `.lan`, IP privadas, o `BACKEND_ORIGIN=remote`) | `server.py:1093-1095`, `config.py:266-276` | `local_only` exige declaración explícita del backend como propio; con `auto` o con origen `remote` se niega y el mensaje dice cómo declararlo |
| 4 | Media | Si la puerta no arranca o el cliente la corta, la llamada pasa (importación fallida, excepción antes de `check`, intérprete borrado, plazo con el GIL retenido) | `hook_entry.py:362-368`, `:373-395`, `hook.py:21-38`, `policy_gate.py:237`, `:275-278` | En el camino `policy-gate`, cualquier excepción imprime una denegación fija hecha con la biblioteca estándar; intérprete borrado y plazo del cliente quedan como límite documentado y `doctor` los dice |
| 5 | Media | Formas corrientes de shell que nombran el fichero y no se detectan (`env -i cat f`, `sudo -u x rm f`, `eval`, `xargs`, `find -delete`, `git rm`/`mv`/`checkout --`, `dd of=`, `[IO.File]::Delete`, tubería a `Remove-Item`, llaves, corchetes y barra invertida, `Remove-Item *.toml`) | `read_classifier.py:304-321`, `:656`, `:731-760`, `:843-844`, `:917`, `:944`; `codex_reads.py:550-563` | Red final: con verbo desconocido cada operando cuenta como lectura, y como escritura si puede nombrar la política tras expandir llaves, corchetes y barras; `include_hidden=True` fuera de Bash |
| 6 | Media | Un enlace duro permite reescribir la política con otro nombre (`ln`, `cp -l`, `mklink /H`) | `read_classifier.py:831-836`, `policy_gate.py:85-93` | El origen de `ln`, `cp -l` y `mklink` cuenta como escritura; con `st_nlink > 1`, comparar con `samefile` contra las políticas ancestro |
| 7 | Media | `..` detrás de un enlace (macOS y Linux) y enlaces creados en la misma orden | `read_classifier.py:666`, `:910`; `policy_gate.py:118` | Evaluar la ruta sin normalizar y la normalizada; si la orden crea un enlace hacia un origen gobernado, denegar |
| 8 | Media | Los otros servidores MCP quedan fuera de la puerta (lectura con la entrega por settings; escritura en todos los clientes) | `policy_install.py:27`, `hooks/hooks.json:108`, `read_classifier.py:158-160`, `:963-968` | Matcher `mcp__.*`: toda ruta de una tool MCP ajena cuenta como lectura, y como escritura si nombra la política |
| 9 | Media | La marca de «política exigida» y el registro de la puerta no están protegidos (`rm <datos>/policy-required`, `disableAllHooks` en ajustes del proyecto) | `extensions.py:497-507`, `policy_gate.py:174-178`, `policy_install.py:117-136` | La comprobación de escritura cubre la marca y los ficheros de ajustes y hooks de los dos clientes cuando hace falta política; `doctor` lee también los ajustes del proyecto |
| 10 | Media | El proveedor puede recibir un nombre que no es el canónico (flujos de NTFS `fichero:flujo`, mayúsculas en macOS) | `extensions.py:577-583` | `_evaluate` quita el flujo en Windows y añade el nombre real de disco en sistemas que no distinguen mayúsculas |
| 11 | Baja | Los topes del análisis se agotan en silencio (más de 200 ficheros en un comodín, más de 8 carpetas por `cd`, más de 2 niveles de `bash -c`) | `read_classifier.py:695-697`, `:889`, `:917`, `:937-939` | Al llegar a un tope, excepción; `check` la convierte en denegación si hay política |

Peso real de los hallazgos de shell (1, 2, 5, 6, 7 y 11): `python -c "open(...)"` ya es un límite aceptado y
un agente decidido tiene esa salida. Se arreglan porque son órdenes directas que nombran el fichero y el
contrato dice que esas sí se paran.

## Respuesta a las siete preguntas del encargo

1. **Puerto HTTP sin autenticador:** sin hallazgo. Los dos montajes usan `auth.protect` (`daemon.py:650`,
   `web/metrics.py:1740-1742`) y el arranque de desarrollo se niega (`:4359`). Exentas: las tres rutas del
   turno, que validan su propio secreto (`turn_api.py:126-138`), y `/api/identity`, que solo da un HMAC.
2. **Eludir `decide` con una ruta:** hallazgos 7 y 10. Enlaces, uniones, `\\?\`, nombres 8.3 y barra final,
   bien resueltos.
3. **Escribir o borrar la política o la marca:** hallazgos 1, 2, 5, 6, 8 y 9. `local_boilerplate`, sin hallazgo.
4. **La puerta no importa, no existe o agota el plazo:** hallazgo 4. Si falla importar el núcleo ya dentro
   de `check`, sí deniega.
5. **Extensión, sumidero o guarda que lanza:** sin hallazgo. Cualquier excepción de una guarda para la
   llamada; un sumidero que lanza otra cosa se cuenta y deja pasar, como dice el contrato.
6. **Filtración de contenido, rutas o tokens:** sin hallazgo de contenido ni de tokens. Las rutas van en
   eventos y denegaciones por diseño.
7. **`local_only` con backend ajeno:** hallazgo 3.

## Candidatos descartados

- Una extensión que registra una ruta del núcleo: gana siempre el núcleo (`web/auth.py:389-394`).
- Cookie para una identidad de extensión: solo se entrega con el token del puerto (`web/auth.py:471-485`).
- Llamadas agrupadas que esquivan guardas o sumideros: las guardas van por fuera y la llamada unida liquida
  su propio evento (`server.py:12985-12987`, `:13163`).
- Sumideros en otros hilos: los hilos de agrupación y de trabajos copian el contexto (`coalesce.py:201`,
  `jobs.py:140`).
- El mod da un resumen de un fichero bloqueado: niega antes de resumir (`mod/read.js:1358-1363`).
- El texto del error de carga de una extensión sale en `local_status` (`extensions.py:276-278`): lo escribe
  la propia extensión; conviene mostrar solo el tipo (entra en T37).
- Recurso compartido UNC cuya raíz está por debajo de la política: exige crear ese recurso; el MCP ya niega UNC.

## Cobertura

- **Revisado entero:** `extensions.py`, `policy_gate.py`, `path_rules.py`, `policy_install.py`,
  `hook_entry.py`, `hook.py`, `hook_classify.py`, `web/auth.py`, `web/turn_api.py`, `checks_extensions.py`.
- **Por rangos:** `read_classifier.py`, `codex_reads.py`, `codex_hooks.py`, `coalesce.py`, `jobs.py`,
  `server.py`, `web/metrics.py`, `daemon.py`, `config.py`, `mod/read.js` y los tests de política y de la puerta.
- **No revisado:** el repo de equipos (su revisión es propia), `web/host_guard.py`, `install.py` y
  `update.py` más allá de los matchers, dependencias y permisos del CI.
- **No comprobado en vivo:** cómo reaccionan Claude Code y Codex a un hook que agota el plazo o no arranca.
