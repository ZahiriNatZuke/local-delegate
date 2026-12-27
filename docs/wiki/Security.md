**Español** · [English](Security.en.md)

# Seguridad

Qué datos salen de tu máquina al usar `local-delegate`, qué protege el proyecto, qué no protege y
cómo comprobar lo que instalas. Cada afirmación indica el módulo que la cumple; las rutas son
relativas a `src/local_delegate/` salvo que se diga otra cosa.

## Qué sale de la máquina y qué no

```mermaid
flowchart LR
  subgraph machine["Tu máquina"]
    client["Cliente: Claude Code, Codex"]
    hooks["Hooks y mod"]
    mcp["MCP local-delegate (stdio o daemon)"]
    files[("Ficheros")]
    log[("Registro de uso")]
    panel["Panel web en 127.0.0.1"]
  end
  backend["Backend: llama-swap local u otro que configures"]
  provider["Proveedor del modelo de tu cliente"]

  client -->|eventos de cada llamada| hooks
  client -->|llamada a una tool| mcp
  hooks -->|comprobar que responde| backend
  mcp -->|lee path| files
  mcp -->|texto o imagen a procesar| backend
  mcp -->|resultado| client
  client -->|contexto de la conversación| provider
  mcp -->|una fila por llamada| log
  log --> panel
```

El backend puede estar dentro o fuera de tu máquina: lo decide `LOCAL_DELEGATE_BASE_URL` (por
defecto `http://127.0.0.1:9292/v1`, en `config.py`).

| Flujo | Qué viaja | Módulo |
| --- | --- | --- |
| Cliente → hooks y mod | La llamada que el cliente va a hacer (herramienta, rutas, orden de shell). Se procesa en tu máquina | `hook_entry.py`, `codex_hooks.py`, `resources/hooks/`, `resources/claude-plugin/` |
| Hooks → backend | Una consulta `GET /models`, con la clave del backend si la hay, para saber si responde. No lleva contenido | `resources/hooks/hook_common.py:_probe` |
| Cliente → MCP | Los argumentos de la tool: texto o una ruta | `server.py` |
| MCP → ficheros | Con `path`, el fichero lo lee el servidor; su contenido no pasa por el cliente | `server.py:_read_input`, `server.py:_check_path` |
| **MCP → backend** | **El contenido a procesar** (texto, trozos de fichero o imagen) y las instrucciones | `server.py:_post_chat_once` |
| MCP → cliente | La respuesta del modelo local. **Entra en la conversación**, así que el proveedor del modelo de tu cliente la recibe | `server.py` |
| MCP → registro de uso | Una fila por llamada, sin el texto de entrada ni la respuesta | `server.py:_log_event` |
| Registro → panel | El panel lee el registro y lo muestra | `web/metrics.py` |

### Si el backend es remoto

Si `LOCAL_DELEGATE_BASE_URL` apunta a otra máquina o a una API de pago, **el contenido delegado
viaja hasta allí** y queda sujeto a lo que ese servicio haga con él.

- La clave del backend se guarda ligada al host para el que se configuró (`keychain.py`).
- Las peticiones con contenido al backend no usan el proxy del entorno (`server.py`, `trust_env=False`).
- A OpenRouter se le pide por defecto no retener ni recolectar datos (`config.py:provider_preferences`);
  `LOCAL_DELEGATE_PROVIDER_PREFS=off` lo quita. Cumplirlo depende del proveedor.
- El nombre de tu máquina se envía a un llama-swap, no a las API de pago (`config.py:backend_headers`).
- El programa no obliga a usar HTTPS: usa HTTPS o una red privada (ver
  [Backend remoto](Remote-backend.md)).
- En una máquina que usa el backend de otra, el turno común envía al daemon de esa máquina el nombre
  del equipo, la tool, el modelo, el rol y tamaños, no el contenido (`remote_turn.py`).
- Si configuras el cliente para usar un daemon que está en otra máquina, los argumentos de cada
  llamada viajan a ese daemon y los ficheros de `path` se leen allí.

### Otras conexiones salientes

| Cuándo | Destino | Módulo |
| --- | --- | --- |
| `doctor` y `update`, para saber si hay versión nueva | `pypi.org` | `update.py`, `checks.py` |
| `doctor --online` | `api.github.com` | `probes.py` |
| `setup`, al descargar motor y modelos | `github.com`, `huggingface.co` | `setup.py`, `resources/setup/profiles.json` |
| `install --provider`, para comprobar el catálogo | El proveedor que elijas | `providers.py` |

No encontramos en el código ningún envío de telemetría o analítica al autor del proyecto.

### Qué queda guardado en tu máquina

- **Registro de uso** (`usage-AAAAMM.jsonl`, en la carpeta de datos del usuario o donde digan
  `LOCAL_DELEGATE_LOG` / `LOCAL_DELEGATE_LOG_DIR`): fecha, tool, modelo, tamaños, duración, **ruta del
  fichero**, host del backend, nombre de la máquina y cliente. No guarda el texto ni la respuesta.
  `local-delegate` no borra estos ficheros por su cuenta. Ver [Configuración](Configuration.md).
- **Telemetría de hooks**: apagada salvo que definas `LD_HOOK_TELEMETRY_LOG`
  (`resources/hooks/hook_common.py`).
- **Volcado de resultados intermedios**: apagado salvo que definas `LOCAL_DELEGATE_DUMP_CHUNK_NOTES`.
  **Ese sí contiene texto generado** a partir de tus ficheros (`server.py:_dump_chunk_notes`).
- Para atribuir cada llamada, el programa lee en local transcripciones del cliente
  (`attribution.py`).

El backend (llama-swap u otro) puede tener sus propios registros; no los controla este proyecto.
Las extensiones instaladas como paquetes de Python se ejecutan dentro del proceso y reciben los
eventos de cada llamada (`extensions.py`): instala solo las que sean de confianza.

## Modelo de amenaza

**Qué protege**

- **Credenciales y arranque del sistema frente a las tools.** Una instrucción maliciosa escondida en
  un documento podría pedir a una tool que lea una clave o escriba un script de arranque. Siempre se
  niega leer y escribir almacenes de credenciales conocidos, ficheros `.env` y rutas de red de
  Windows, y escribir en carpetas de arranque y ficheros de configuración que ejecutan código
  (`resources/hooks/path_rules.py`, `path_guard.py`). Puedes añadir rutas con
  `LOCAL_DELEGATE_DENY_PATHS` y limitar las tools a unas carpetas con `LOCAL_DELEGATE_ALLOWED_DIRS`.
- **El puerto del daemon y del panel.** Escucha en `127.0.0.1` por defecto, rechaza peticiones con un
  `Host` u `Origin` ajenos (`web/host_guard.py`) y exige siempre el token (`web/auth.py`). La CLI, el
  puente y los hooks no se lo mandan a nadie que no demuestre tenerlo ya (`port_identity.py`). Ver [Daemon](Daemon.md).
- **La clave del backend.** No se envía a un host distinto del configurado (`keychain.py`,
  `providers.py:SameOriginRedirect`).

**Contra quién**: contenido no confiable que intenta manejar al asistente, páginas web que intentan
alcanzar un servicio local y errores de configuración habituales.

**Qué no pretende proteger**

- Frente a alguien que ya ejecuta código con tu usuario, o a un asistente decidido a saltarse las
  barreras con otro programa.
- Con `LOCAL_DELEGATE_ALLOWED_DIRS` vacío (el valor por defecto), las tools pueden leer cualquier
  fichero que tu usuario pueda leer y que no esté en la lista protegida.
- El puerto exige siempre un token, pero un programa que corre con tu usuario puede leerlo del almacén
  del sistema, igual que lo leen tus clientes.
- Claude Code manda él mismo la cabecera que le da `local-delegate token --header`, sin comprobar antes
  quién ocupa el puerto: con el daemon parado, otro usuario de la máquina que lo tomara la recibiría.
- Con el puerto publicado y `LOCAL_DELEGATE_ALLOWED_DIRS` vacío, quien tenga el token lee con las
  tools cualquier fichero que no esté en la lista protegida: `doctor` lo avisa.
- Servir a mano la aplicación del panel con `uvicorn` no está soportado: no monta la puerta del
  puerto.
- La lista protegida se aplica a las tools de `local-delegate`, no a las herramientas propias del
  cliente.
- La ocultación de valores que parecen secretos en las respuestas es de mejor esfuerzo y no afecta a
  lo que se envía al backend (`secrets_mask.py`).
- El modelo local puede equivocarse: revisa lo que importe.

## La puerta de política y sus límites

Un fichero `.local-delegate-policy.toml` marca qué rutas se bloquean (`block`) o solo pueden ir a un
backend propio (`local_only`). **El paquete no trae ningún evaluador de políticas**: hace falta una
extensión que las evalúe. Sin ella, el fichero no bloquea nada, salvo que la política esté marcada
como obligatoria en la máquina, y entonces se deniega (`extensions.py`). En modo `report` se registra
el evento y no se bloquea.

La puerta es un hook de Claude Code y de Codex que consulta la política antes de que el asistente
lea un fichero (`resources/hooks/policy_gate.py`, `policy_install.py`). La instalan `install` y
`update`; en Codex hay que aprobarla además en `/hooks`. `local-delegate doctor` avisa si falta.

**Lo que cubre, comprobado en `tests/test_policy_gate.py`, `tests/test_policy_gate_escapes.py` y
`tests/test_policy_paths.py`**

- `Read`, `NotebookEdit` y las órdenes de `Monitor`, además de las de `Bash` y `PowerShell`.
- `Edit` y `Write` sobre el propio fichero de política, también por un enlace o por otro nombre del
  mismo fichero (enlace duro). Además, `Edit` sobre un fichero bloqueado se trata como una lectura.
- Las órdenes de shell que nombran el fichero (`policy_paths.py`): varios ficheros y tuberías,
  redirecciones, `cd`, `$(…)`, comodines y llaves, envoltorios con opciones (`env -i`, `sudo -u`,
  `timeout`), `eval`, `xargs`, `find -delete` o `-exec`, `bash -c`, `cmd /c`, `pwsh -c`, `git rm` y
  `[IO.File]`. Con una orden que la puerta no conoce, cada palabra que sea un fichero cuenta como
  lectura, y como escritura si nombra la política.
- Escribir, mover, reemplazar o borrar la política con esas mismas formas, incluido copiar otra
  encima (`cp otra/.local-delegate-policy.toml .`) y `2>`, `>|` o `&>`.
- Crear un enlace hacia un fichero que está bajo una política en `enforce`, se pueda leer o no.
- En Claude Code, las herramientas de otros servidores MCP: toda ruta de sus argumentos cuenta como
  lectura, y como escritura si nombra la política. En Codex, solo las que por su nombre leen.
- En Codex, además, `apply_patch` sobre la política y variables con un valor escrito en la misma
  orden.
- Si hay un evaluador instalado o la política es obligatoria, el asistente no puede cambiar ni borrar
  la marca de «política obligatoria», ni los ficheros `settings.json` y `settings.local.json` de una
  carpeta `.claude`, ni `hooks.json` y `config.toml` de una carpeta `.codex`. `install` y `update` sí
  los escriben, y una persona también.
- En ese mismo caso tampoco puede cambiar ni borrar lo que una extensión instalada guarda en la
  carpeta de datos: la carpeta `<nombre>/` y el fichero `<nombre>.toml`, con el nombre de su punto
  de entrada (su rol, su registro de auditoría). Leerlos sí puede, y `local_boilerplate` se niega a
  escribirlos.
- Tampoco puede, entonces, mover, renombrar ni borrar la carpeta de datos ni una que la contenga,
  escribir o copiar encima de la carpeta de datos, ni crear un enlace hacia ninguna de ellas; crearla
  y leerla sí. Eso vale también cuando la orden toma la carpeta de otro sitio (una tubería, un bucle,
  una variable puesta en la misma orden) y cuando la escribe con una variable del sistema (`$HOME`,
  `$env:LOCALAPPDATA`). Tampoco puede extraer un archivo comprimido, editar en masa ni borrar lo que
  lista otra orden cuando el alcance incluye la carpeta de datos, ni ejecutar dentro de ella algo que
  escribe donde está (`git reset`, un programa que la puerta no conoce). Un `find -name` cuyo patrón
  no puede coincidir con nada protegido sí pasa.
- Con la política en uso, una orden cuyo programa o cuya ruta no se puede saber sin ejecutarla se
  deniega (`$x fichero`, `eval "$x"`, `Remove-Item @opciones`). Antes se resuelve lo que se puede: las
  variables puestas en la misma orden, las del sistema, `$(which x)` y los lanzadores
  (`Start-Process`, `iex`, `bash -c`).

**Qué pasa si la puerta se cae**

- Si la evaluación falla (extensión con error, fichero de política ilegible, tiempo agotado) o la
  orden pasa los topes del análisis (más de 200 ficheros en un comodín, demasiadas carpetas u órdenes
  anidadas), se deniega cuando hay una política a la vista.
- Si hay un evaluador instalado o la política es obligatoria, una orden que no se pudo analizar entera
  se deniega esté donde esté, salvo que lo que falte sea solo una lectura; también la que llega
  codificada (`-EncodedCommand`). Si no se da ninguno de los dos casos, ni un plazo agotado ni una
  carpeta que no se puede mirar deniegan nada.
- Si falla la propia puerta (una importación rota, sin memoria), la llamada se deniega con un mensaje
  fijo. En Codex, solo si la carpeta de la sesión está bajo una política.
- Si el intérprete registrado ya no existe, el paquete no llega a cargarse o el cliente corta el hook
  por plazo, **la llamada pasa**. `doctor` da error si falta el intérprete, si falta la puerta o si
  `disableAllHooks` está activo en los ajustes de la persona o del proyecto.

**Lo que no cubre**

- La herramienta `Grep`.
- La política controla la lectura: escribir con `Write` en una ruta bloqueada no se impide, salvo
  que sea el fichero de política.
- Un argumento con una variable que no se puede resolver sin ejecutar la orden (`cat "$F"`); las que
  la propia orden pone y las del sistema que llevan a la carpeta personal y a la de datos sí se
  resuelven.
- Lo que abra o escriba un programa por sí mismo: los que tienen su propio lenguaje (`python -c`, un
  script, `sed` con su orden `w`, `awk`), `git show` y similares, una lista de ficheros guardada en
  otro fichero, y otra máquina o un contenedor (`ssh`, `docker run`).
- Órdenes recursivas sobre una carpeta. En un repo con política, `git clean -fdx`, `git checkout .` o
  `git stash -u` pueden llevarse un fichero de política sin nombrarlo.
- Un enlace duro que ya existía: es otro nombre del mismo fichero.
- En Codex, las herramientas de otros servidores MCP que no leen según su nombre.
- opencode.

**Qué exige `local_only`.** Las herramientas de local-delegate solo procesan ese fichero si alguien
declaró el backend como propio: `LOCAL_DELEGATE_BACKEND_KIND=llama-swap`, o
`LOCAL_DELEGATE_BACKEND_ORIGIN=local` con el backend en esta misma máquina. Lo que se deduce de la
dirección no basta, porque un proxy local puede reenviar a una API de pago, y con
`LOCAL_DELEGATE_BACKEND_ORIGIN=remote` se niega siempre (`server.py`, `tests/test_extension_policy.py`).
Es una declaración tuya: el programa no comprueba adónde reenvía ese backend.

La puerta analiza órdenes: reduce los accidentes y las órdenes directas, pero no aísla el sistema, y
quien quiera esquivarla con un programa propio puede. En una instalación de equipos lo que lo delata
es el servidor, que sigue la cadena de auditoría de cada máquina. Para ficheros que no deben leerse
nunca, usa permisos del sistema operativo u otra cuenta.

## Divulgación de vulnerabilidades

La política completa está en
[`SECURITY.es.md`](https://github.com/ZahiriNatZuke/local-delegate/blob/main/SECURITY.es.md)
([inglés](https://github.com/ZahiriNatZuke/local-delegate/blob/main/SECURITY.md)). En resumen:

- Solo recibe parches la última versión publicada.
- Reporta por
  [Private vulnerability reporting](https://github.com/ZahiriNatZuke/local-delegate/security/advisories/new),
  no en un issue público.
- El proyecto lo mantiene una persona en su tiempo libre: no hay SLA ni programa de recompensas.

## Cómo verificar una versión

Desde la 0.58.0, `publish.yml` publica en cada versión un SBOM CycloneDX 1.5 de las dependencias de
ejecución (adjunto a la GitHub Release como `local-delegate-mcp-X.Y.Z.cdx.json`) y attestations
firmadas sobre el wheel y el sdist: la procedencia del build y el SBOM. Desde la 0.59.0 hay además un
SBOM del panel web que viaja en la rueda (`local-delegate-mcp-panel-X.Y.Z.cdx.json`), también firmado:
sus paquetes de npm, Chart.js y la tipografía.

Descarga el fichero de PyPI (los de la GitHub Release son los mismos solo desde la 0.59.0) y compruébalo con la CLI de GitHub:

```bash
gh attestation verify local_delegate_mcp-X.Y.Z-py3-none-any.whl --repo ZahiriNatZuke/local-delegate
gh attestation verify local_delegate_mcp-X.Y.Z-py3-none-any.whl --repo ZahiriNatZuke/local-delegate \
  --predicate-type https://cyclonedx.org/bom
```

La attestation demuestra que el fichero salió de ese workflow en este repositorio; no dice que el
código esté libre de fallos. Ver [Publishing](Publishing.md).
