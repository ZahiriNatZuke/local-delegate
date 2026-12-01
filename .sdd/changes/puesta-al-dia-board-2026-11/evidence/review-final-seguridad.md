# Revisión final de seguridad (T37) — rama `chore/puesta-al-dia-0-57-0`

Revisión de solo lectura del diff `origin/main...HEAD` (PR #742, 0.57.0). Sin cambios de código, sin
backend. Las pruebas corrieron en un temporal con `PYTHONPATH=src`, `LOCAL_DELEGATE_LOG` a un temporal
y servidores HTTP en `127.0.0.1` cerrados al acabar.

## Resumen

| Gravedad | Confirmados |
|---|---|
| Crítica | 0 |
| Alta | 0 |
| Media | 0 |
| Baja | 1 |

Además, 3 observaciones teóricas sin camino de ataque comprobado (abajo, marcadas).

## Confirmado

### Las citas de `local_summarize` copian la línea entera del fichero, secretos incluidos

- **Gravedad**: baja.
- **Dónde**: `src/local_delegate/citations.py:138-155` (`summary_block`) y `:74-93` (`for_extract`);
  el recorte es `_trim` (`:43-45`, 160 caracteres). Se llama desde `server.py:1253` y `server.py:10593`.
- **Camino**: un fichero permitido por `path_guard` (código o config que no casa con las reglas de
  credenciales, p. ej. un `settings.py` con `API_TOKEN = "…"`) se resume con `path`. Basta con que el
  resumen del modelo nombre el identificador (`API_TOKEN`, que `_has_code_shape` acepta por llevar
  `_`): el programa busca ese identificador en la entrada y añade al resultado la línea literal, con
  el valor. Un documento con instrucciones inyectadas puede forzar que el modelo nombre el
  identificador, y entonces la copia es determinista. Así el valor entra en el contexto de Claude
  (y en el transcript) aunque el resumen no lo diga, que es justo lo que `path` promete evitar.
- **Límite**: no cruza ninguna frontera de `path_guard`: los ficheros de credenciales siguen
  bloqueados antes de leerse, y quien llama podría leer ese fichero con `Read`. Lo que cambia es que
  una línea con un secreto llega sin que nadie la pida.
- **Cómo se comprobó**: `citations.summary_block("The module reads `API_TOKEN` at start.", contenido)`
  sobre un contenido de tres líneas con un token falso devolvió
  `L2: «API_TOKEN» → API_TOKEN = "sk-FAKE-…"`, con el valor completo.
- **Arreglo propuesto**: en el texto citado, ocultar el valor de las asignaciones con aspecto de
  secreto (nombre con `key|token|secret|password|passwd|credential|auth` y un literal a la derecha,
  o un literal de alta entropía de 20 caracteres o más) y dejar solo `NOMBRE = «…»`, conservando el
  número de línea, que es lo que sirve para leer el rango. Test: el mismo caso de arriba no devuelve
  el valor y sigue dando `L2`.

## Superficies revisadas sin hallazgo explotable

- **Credenciales (`credential_store.py`, `keychain.py`)**: el secreto entra por stdin (`secret-tool`,
  `security -i`) o por la API de Windows, nunca en `argv`; en macOS se rechazan comillas, barras y
  saltos de línea antes de construir la orden (`credential_store.py:295`). La clave queda atada al
  origen normalizado del backend (`keychain.origin`, `api_key_service`), así que no viaja a otro host.
- **Panel (`web/metrics.py`, `web/auth.py`)**: `POST /api/llamaswap/watch` exige token y `Origin` del
  panel; las rutas `/api/hook/*` exigen token, loopback, sin `Origin` y `application/json`
  (preflight que no se concede). La cookie es `HttpOnly; SameSite=Lax`.
- **`setup --serve`**: la clave se genera en la máquina (0600), no va en la unidad, en `argv` ni en
  cloud-init; el contenedor publica solo en `127.0.0.1`; dominio, puerto e imagen se validan con
  listas cerradas antes de sustituir en las plantillas (`setup.py:654-661`); `sed` usa `|` y la
  imagen no puede contenerlo.
- **Clave en redirecciones**: `setup.py:793` usa `add_unredirected_header`; `remote_gpu_poc.py`
  quita `Authorization` al cambiar de origen. Comprobado con dos servidores locales: una 302 a otro
  puerto llega sin `Authorization`; una 302 al mismo origen la conserva. Los clientes `httpx` del
  backend no siguen redirecciones.
- **`path_guard` y su caché (`path_rules.py:286-311`)**: la caché guarda solo las bases resueltas,
  con clave por todo lo que leen y 15 s de vida; la ruta pedida se resuelve en cada llamada.
- **`local_job`**: la herramienta se ejecuta con su función normal, así que `_read_input` aplica
  `path_guard` también en el hilo del trabajo (no depende del contexto de la petición); se rechazan
  `target` y las tools que escriben (`server.py:12068-12101`).
- **`gpu_contention.py`**: de la URL solo sale un entero (`urlsplit(...).port`); los programas van
  por `argv` con ruta absoluta (`autostart.resolve_argv`), sin shell, con tope de 3 s por sonda, y
  todo fallo devuelve `None`.
- **`transcript_digest.py`**: texto a texto, sin disco ni red; el aviso al usuario lleva solo
  longitudes y el tipo de transcript.
- **Empujón al prompt del subagente (`subagent_nudge.py`, `hook_common.nudged_input`)**: añade un
  texto fijo de i18n al final del `prompt`, conserva el resto de la entrada y no devuelve
  `permissionDecision`, así que no salta el permiso del usuario; nada de la entrada se interpreta.
- **Prefiltro del mod de lectura (`read.js`, `read_classifier.py`, `TEXT_DROP_FLAGS`)**: decide si
  vale la pena llamar al clasificador para resumir lecturas grandes; no es una frontera de acceso
  (la protección de credenciales de las `local_*` está en `path_guard`, del lado del servidor).
- **`site/`, `docs/launch/`, GIF**: solo enlaces `https` a github.com, pypi.org y la propia página;
  sin scripts externos; el único `innerHTML` pinta textos fijos de la página. El nombre del autor
  es el mismo que ya publican `LICENSE` y `pyproject.toml`. El GIF (`docs/assets/demo.gif`, 120
  fotogramas) se grabó con datos de muestra: los fotogramas revisados muestran proyectos ficticios
  (`webshop`, `api-gateway`) y ninguna ruta, host ni correo.

## Observaciones teóricas (sin camino comprobado)

1. **Los trabajos no están atados al cliente que los lanzó** (`jobs.py:133`, `server.py:12166`).
   Cualquier cliente del daemon con el id puede ver el resultado o cancelarlo. El id tiene 32 bits
   aleatorios (`secrets.token_hex(4)`) y caduca a los 30 min, así que adivinarlo no es práctico, y
   todo cliente del daemon ya tiene el token y podría pedir la misma lectura. Si algún día el daemon
   sirve a usuarios distintos, guardar el cliente en el `Job` y comprobarlo en `status`/`cancel`.
2. **`is_panel_origin` acepta cualquier `https://*.ts.net`** (`web/auth.py:149-150`), no solo la
   máquina propia. Con `SameSite=Lax` y `ts.net` en la lista de sufijos públicos, la cookie no viaja
   desde la página de otro tailnet, y la única ruta que lo usa abre una vigía de recarga; no se
   encontró un uso dañino. Endurecerlo: aceptar solo el nombre de `Host` de la propia petición
   cuando termina en `.ts.net`.
3. **Caché de bases de `path_rules`**: si alguien convierte una carpeta protegida en un enlace en
   los 15 s de vida de la caché, la forma resuelta nueva no se ve hasta que caduca. Hace falta poder
   crear enlaces en el HOME del usuario, que ya da acceso directo a esos ficheros; las reglas por
   nombre siguen aplicando.
