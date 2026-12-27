**Español** · [English](Configuration.en.md)

# Configuration

Todo se configura por variables de entorno (en el bloque `env` de tu config MCP, o en el shell).
Nada está hardcodeado.

Una variable **vacía o solo con espacios cuenta como no puesta** y toma el valor por defecto de su
tabla: así una entrada con `"${VAR}"` que expande a nada no deja, por ejemplo, el host del puerto
en «todas las interfaces» o el modelo en blanco. Los interruptores (`LOCAL_DELEGATE_WEB`,
`LOCAL_DELEGATE_FEEDBACK`…) siguen leyendo la vacía como apagado.

## Endpoint

| Variable | Default | Descripción |
|---|---|---|
| `LOCAL_DELEGATE_BASE_URL` | `http://127.0.0.1:9292/v1` | Endpoint OpenAI-compatible |
| `LOCAL_DELEGATE_API_KEY` | *(vacío)* | Bearer token, si el endpoint lo exige. En macOS, si falta, se lee del Llavero (servicio `local-delegate-remote`) |
| `LOCAL_DELEGATE_BACKEND_ORIGIN` | `auto` | `local`/`remote` fuerzan el origen del cómputo; `auto` lo deduce del host de `BASE_URL` (loopback = local). Decláralo si llegas al backend por un **túnel** (`ssh -L 9292:…`, port-forward de Tailscale): el endpoint se ve en `127.0.0.1` y el dashboard reportaría cómputo local para inferencia que salió de la máquina. Con `remote`, una política `local_only` se niega siempre; con `local` y el backend en loopback, cuenta como propio |
| `LOCAL_DELEGATE_BACKEND_KIND` | `auto` | `llama-swap` u `other` (una API de pago) fuerzan el tipo de backend; `auto` lo deduce del host de `BASE_URL`. Una política `local_only` exige declararlo: con esta y `LOCAL_DELEGATE_BACKEND_ORIGIN` en `auto` se niega, aunque el host sea de loopback o de la red privada ([Seguridad](Security.md)) |
| `LOCAL_DELEGATE_PROBE_TIMEOUT_S` | según el origen | Segundos que el hook de lectura espera a `GET /models` antes de dar el backend por caído. Sin ella: 0,3 en local, 1,5 en remoto y 3 en una API de pago. Admite de 0.1 a 10 (con punto decimal); otro valor se ignora, se usa el plazo por defecto y `doctor` lo dice |
| `LOCAL_DELEGATE_TIMEOUT` | `180` | Timeout HTTP (segundos) |
| `LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS` | `2` | Máximo de llamadas al backend simultáneas por proceso; en el daemon se comparte entre clientes |
| `LOCAL_DELEGATE_MACHINE_NAME` | *(nombre corto del equipo)* | Nombre de esta máquina en el log de uso (`host`) y en la cabecera `X-Local-Delegate-Host` que va al backend. Solo letras, dígitos, `.`, `_` y `-` (máx. 64). Útil si dos equipos se llaman igual. Ver [Savings & metrics](Savings-and-metrics.md#concurrencia-máquina-de-origen-y-fases-desde-la-045) |

Para una Mac que usa llama-swap en otra máquina, conserva el MCP en la Mac, fija
`LOCAL_DELEGATE_AUTOSTART=0` y guarda `LOCAL_DELEGATE_API_KEY` en el Llavero. Ver
[Backend remoto Mac → PC](Remote-backend.md).

## Catálogo de modelos (roles)

Los defaults apuntan a un setup de referencia con llama-swap; cámbialos por los ids de tu backend.

Largo, código y visión son los modelos que ganaron la medición de septiembre de 2026 (antes
`llama31-8b`, `qwen25-coder-14b` y `qwen3-vl-8b`). En una GPU de 16 GB, medida con `gemma3-4b` cargado
al lado, la configuración de referencia es: Qwen3.8 27B (`UD-IQ3_XXS`, denso, sin `-ncmoe`, desde la 0.57.0; antes
Gemma 4 26B-A4B con `-ncmoe 12`, que queda de respaldo) con `--ctx-size 38400`, Qwen3.6-35B-A3B
con `-ncmoe 20 --ctx-size 16384`, los dos con `--reasoning off`, y Gemma 4 12B con su `--mmproj`,
`--batch-size 2048 --ubatch-size 2048` (sin eso aborta al procesar una imagen). Con menos expertos en
RAM van más rápidos, pero Windows desaloja al modelo pequeño de la VRAM para hacerles sitio.

| Variable | Default | Rol |
|---|---|---|
| `LOCAL_DELEGATE_MODEL_MECHANICAL` | `gemma3-4b` | clasificar, extraer, resumen corto |
| `LOCAL_DELEGATE_MODEL_LONG` | `qwen38-27b` (respaldo: `gemma4-26b-a4b`) | documentos largos |
| `LOCAL_DELEGATE_MODEL_CODE` | `inkling2-mini` | código: Inkling 2 Mini IQ3_S, que razona siempre (llama.cpp ≥ b12828, ~10 GB de RAM y ~13 GB de VRAM de pico). Trae sus [valores de modelo](#valores-de-modelo). Sin esa entrada en tu catálogo, el anterior: `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b`; `doctor` lo propone si tu backend lo sirve y no el otro |
| `LOCAL_DELEGATE_MODEL_VISION` | `qwen36-35b-a3b-vision` | visión (imagen→texto, `local_describe_image`): Qwen3.6 35B-A3B con `--mmproj`, ~14 GB de RAM y ~11 GB de VRAM. Alternativa ligera (~10 GB de RAM, ~9 GB de VRAM) para máquinas con menos VRAM: `LOCAL_DELEGATE_MODEL_VISION=gemma4-12b`; `doctor` la propone si tu backend la sirve y no la otra |
| `LOCAL_DELEGATE_LONG_INPUT_CHARS` | `6000` | umbral mecánico↔largo |
| `LOCAL_DELEGATE_EXTRACT_TABLE_LONG` | `1` | `local_extract` manda al rol `long` una entrada por debajo del umbral que trae una tabla (HTML, ARIA, Markdown/GFM, CSV o TSV), también con un solo campo, y lo dice en `role_reason` (respuesta, con el `format` visto, y log). Tarda más, puede cargar el modelo largo y su respaldo es el de `code`; `0` lo apaga. Lo lee el servidor al arrancar; ver [Tools](Tools#local_extract) |
| `LOCAL_DELEGATE_SUMMARIZE_TABLE_LONG` | `1` | La misma regla para `local_summarize` (#650): una entrada pequeña con tabla va al rol `long`, el resumen acaba con un aviso que nombra el formato y la fila del log lleva `role_reason`. `0` lo apaga. Lo lee el servidor al arrancar; ver [Tools](Tools#local_summarize) |
| `LOCAL_DELEGATE_CITATIONS` | `1` | Bloque «Datos con su línea» de `local_summarize` y `_local_delegate.citations` de `local_extract` (REQ-083, REQ-084), calculados por el programa. `0` lo apaga |
| `LOCAL_DELEGATE_STRUCTURED_SUMMARY` | `0` | `local_summarize` sigue la estructura de un Markdown (solo modelo largo); experimental, ver [Tools](Tools#resumen-por-secciones-experimental-apagado) |
| `LOCAL_DELEGATE_MAX_CHARS_MECHANICAL` / `_LONG` / `_CODE` | `20000` / `48000` / `20000` | tope de chars de entrada **por rol**: por encima, las tools que reducen (`local_summarize`, `local_lint_summary`, `local_commit_msg`, `local_explain_code`, `local_extract`) hacen map-reduce y las que transforman trocean |
| `LOCAL_DELEGATE_MAX_IMAGE_MB` | `8` | tope de tamaño de imagen para `local_describe_image` |
| `LOCAL_DELEGATE_DUMP_CHUNK_NOTES` | *(vacío: apagado)* | carpeta **local** donde cada operación troceada (map-reduce) deja un JSON con la salida de cada paso (map, reagrupado, reduce). Solo para medir: no va al log de uso ni al panel y nunca sale de la máquina. El log de uso ya guarda los pasos **sin texto** (campo `steps`). Lo lee el daemon al arrancar |
| `LOCAL_DELEGATE_CHUNK_CHARS` | `3500` | tamaño de trozo al partir documentos largos (`local_translate`, `local_delegate`) |
| `LOCAL_DELEGATE_CHUNK_MAX_TOKENS` | `2048` | techo de `max_tokens` por trozo |
| `LOCAL_DELEGATE_CHUNK_MIN_CHARS` | `400` | trozo mínimo: por debajo ya no se vuelve a partir aunque el modelo trunque |
| `LOCAL_DELEGATE_COMMIT_LANGUAGE` | *(vacío = el idioma vigente del producto)* | Idioma del mensaje de `local_commit_msg`, entero (primera línea y cuerpo): un código (`es`, `en`, `fr`, `pt`, `de`, `it`, también `es-CU`) o un nombre (`catalán`); lo que no reconoce se usa tal cual. Vacío (desde la 0.36.0): el idioma vigente del producto (`LOCAL_DELEGATE_LANG`, la preferencia o el sistema). `diff`: la regla de antes, el idioma predominante de los textos del diff. No le afecta `LOCAL_DELEGATE_OUTPUT_LANGUAGE`. La orden va solo en la llamada que redacta el mensaje, no en las notas intermedias del map-reduce |
| `LOCAL_DELEGATE_OUTPUT_LANGUAGE` | *(vacío = el idioma vigente)* | Idioma en que `local_summarize`, `local_lint_summary`, `local_explain_code` y `local_describe_image` piden responder al modelo, para idiomas fuera de `es`/`en` (`fr`, `pt`, `de`, `it` o texto libre, como `português`). Texto de 1 a 40 caracteres, sin saltos de línea ni caracteres de control; uno no válido se ignora y `doctor` y `local_status` avisan. La orden va en cada paso del troceado. No cambia los textos de interfaz (recibos, errores, `local_status`, hooks, panel), que siguen a `LOCAL_DELEGATE_LANG`, ni `local_commit_msg`, `local_translate` ni las demás tools. `doctor` y `local_status` muestran el valor efectivo y su origen |

> El chunking existe porque traducir/reescribir produce tanta salida como entrada: con una sola
> llamada un documento de 20 000+ chars choca contra `max_tokens` y vuelve cortado. `CHUNK_CHARS`
> se elige para que la salida de un trozo quepa holgada bajo `CHUNK_MAX_TOKENS` (3500 chars ≈
> 875-1200 tokens contra un techo de 2048). Súbelo solo si tu modelo tolera respuestas más largas.

> `local_delegate` (tool genérica) valida su parámetro `model` contra el conjunto de estos 4 ids
> de texto. `MODEL_VISION` queda fuera a propósito: ese rol no arma payload texto→texto.
> Si dos roles apuntan al mismo id, el catálogo se deduplica sin problema, y **cada rol conserva su
> tope de entrada**: con `LONG` y `CODE` en el mismo modelo, un resumen largo sigue usando los 48 000
> chars del rol largo. Antes el tope se guardaba por nombre de modelo y el último rol pisaba al otro.

## Respaldo entre modelos

Cuando el modelo de un rol falla por culpa del propio modelo, la delegación puede saltar a otro. Las
cadenas se declaran **por rol**, no por nombre de modelo, así que siguen valiendo si cambias los
modelos por defecto. `local_status` muestra cómo quedan resueltas y `local-delegate doctor` avisa si
una variable nombra algo que no existe.

| Variable | Default | Qué hace |
|---|---|---|
| `LOCAL_DELEGATE_FALLBACK` | `1` | `0` lo apaga |
| `LOCAL_DELEGATE_FALLBACK_MAX_HOPS` | `2` | saltos máximos por llamada |
| `LOCAL_DELEGATE_FALLBACK_CODE` | `loaded,long` | cadena del rol de código |
| `LOCAL_DELEGATE_FALLBACK_LONG` | `loaded,code` | cadena del rol largo |
| `LOCAL_DELEGATE_FALLBACK_MECHANICAL` | `loaded,long` | cadena del rol mecánico |

> **Cómo se escribe una cadena:** roles (`mechanical`, `long`, `code`), el paso `loaded` o ids del
> catálogo, separados por comas y en orden. Lo repetido y el propio modelo del rol se quitan solos;
> lo que no sea ni rol, ni `loaded`, ni modelo del catálogo se ignora. **`none` desactiva** el
> respaldo de ese rol: una variable vacía también, pero en Windows fijarla a vacío la borra y el rol
> volvería a su cadena por defecto. Visión no tiene respaldo. **Ninguna cadena por defecto lleva al
> modelo mecánico** desde código o largo.
>
> **`loaded`** son los modelos que **ya están cargados** y tienen una celda aprobada de la
> [afinidad](Tools.md#afinidad-usar-el-modelo-que-ya-está-cargado) para esa tool, distintos del que
> falló. Se resuelve en el momento del salto y nunca carga nada; si no hay ninguno, el paso se salta
> sin gastar salto. Con las celdas de hoy solo tiene miembros para el rol mecánico (en
> `local_translate`, `local_lint_summary` y `local_delegate`); para código y largo las cadenas
> efectivas son `code → long` y `long → code`. `residente` y `resident` se siguen aceptando como
> sinónimos obsoletos de `loaded`, y `doctor` pide renombrarlos.

**Cuándo salta, y cuándo no.** Solo los fallos **del modelo** (un 5xx, una respuesta rota) pasan al
siguiente de la cadena, y cada salto exige que el anterior fallara también por el modelo. Un modelo
que **no se pudo cargar** (falta de memoria, error de carga) salta **solo a `loaded`** y sin
segundo salto: saltar a otro modelo grande encadenaría swaps y OOM. **Si no hay nada en `loaded`, no
salta** y vuelve el error de siempre: antes saltaba al modelo mecánico, que sin residente había que
cargar (consecuencia aceptada). La excepción es la afinidad: si el alternativo que eligió el daemon
falla por capacidad, se prueba el modelo del rol y luego su cadena. No saltan un 4xx (incluido el
desborde de contexto), un backend caído, un timeout de lectura con el modelo ya cargado ni un
razonamiento que agotó `max_tokens`: vuelve el error de siempre. El salto **suelta su plaza de
concurrencia**, pide turno para el modelo nuevo y vuelve a pedir plaza (el tope de
`MAX_CONCURRENT_REQUESTS` se mantiene), y `local_delegate` con `model` explícito no salta nunca.

**Un candidato que no admite la entrada se salta sin llamarlo**: su tope (`LOCAL_DELEGATE_MAX_CHARS_*`
del rol que lo usa) tiene que cubrir lo que se va a enviar. Por eso, con los topes por defecto, **en un
resumen por partes de un documento largo el respaldo no entra nunca**: los trozos miden
0,8 × 48 000 = 38 400 caracteres y ningún otro rol admite más de 20 000. Un documento que cabe en
una sola llamada sí puede saltar, si mide 20 000 caracteres o menos.

La respuesta dice qué modelo respondió, en lugar de cuál y por qué, detrás del contenido; en
`local_extract` va en `_local_delegate.fallback` y en `local_boilerplate` en el recibo, nunca en el
fichero. En un documento por trozos, el modelo cambia como mucho una vez: desde el trozo que saltó,
el resto va directo al respaldo. Si fallan también los respaldos, vuelve el error del modelo pedido
con una línea que lista lo que se probó.

## Enfriamiento por modelo

Un modelo que falla varias veces seguidas deja de recibir peticiones durante un rato, y vuelve solo
cuando vence. El estado lo comparten el daemon y los procesos stdio de la máquina
(`cooldown.json`, junto al log de uso) y sobrevive a un reinicio. Si ese fichero no se puede leer,
se sigue como si no hubiera enfriamiento: nunca bloquea ni hace fallar una delegación.
`local_status` lista los modelos enfriados, con los segundos que les quedan y cuántas veces seguidas
han vuelto a entrar sin un éxito de por medio.

Hasta la 0.34.0 el fichero se llamaba `enfriamiento.json`. El daemon arranca desde él si aún no
hay `cooldown.json` (si están los dos, manda el nuevo). Desde la 0.35.0 también lo escribía,
con sus claves viejas, para los hooks de una versión anterior; en la 0.38.0 esa doble escritura
se retiró. Un `enfriamiento.json` que ya exista no se toca: puedes borrarlo. Si tienes
hooks de una versión vieja, `local-delegate update` los cambia para que vuelvan a ver el
enfriamiento.

Cada vez que un modelo **entra** en enfriamiento, **vuelve a entrar** o **se recupera**, se añade
una línea a `cooldown-events.jsonl` (antes `enfriamiento-eventos.jsonl`, que se sigue leyendo),
junto al log de uso: modelo, hora, clase del fallo, espera y reentradas, nunca prompts ni rutas.
`cooldown.json` solo guarda el presente; este
registro es lo que permite contar después cuántos episodios hubo y cómo acabaron. Para saber si los
números de abajo convienen, `uv run python scripts/measure_cooldown.py --since AAAA-MM-DD` lo
cruza con el log de uso y responde «cambiar», «se quedan» o «no concluyente» (con menos de 5
episodios y 10 fallos que cuenten no hay datos para decidir).

| Variable | Default | Qué hace |
|---|---|---|
| `LOCAL_DELEGATE_COOLDOWN` | `1` | `0` lo apaga |
| `LOCAL_DELEGATE_COOLDOWN_FAILURES` | `3` | fallos seguidos que enfrían el modelo |
| `LOCAL_DELEGATE_COOLDOWN_S` | `120` | espera de la primera vez, en segundos |
| `LOCAL_DELEGATE_COOLDOWN_MAX_S` | `900` | tope de la espera: tras vencer, cada fallo la dobla hasta aquí |

> **Qué cuenta:** solo los fallos del modelo (un 5xx que no es de carga, una respuesta rota) y un
> timeout con el modelo **ya cargado**. No cuentan los errores de conexión, los 4xx, un modelo que no
> se pudo cargar ni un razonamiento que agotó `max_tokens`; tampoco ponen el contador a cero. Un éxito
> sí.
>
> **Los valores por defecto (3 fallos, 120 s, tope 900 s) no están medidos.** La medición de 90 días
> (del 2026-09-15 al 2026-12-14) salió «no concluyente»: hubo 1 episodio y el mínimo para decidir son
> 5. Se quedan como punto de partida, y son configurables a propósito.
>
> El daemon lee estas variables al arrancar: para cambiarlas hay que reiniciarlo.

## Corte por backend inalcanzable

El mismo mecanismo que el enfriamiento, pero para la **conexión** con el backend. Con el backend
inalcanzable (una VPN corporativa que impide resolver el nombre de la tailnet, la red caída) cada
`local_*` falla en milisegundos, y el agente las seguía llamando porque las instrucciones dicen que
delegue. Tras varios **fallos de conexión** seguidos (`connection_failure`: `dns`, `refused`,
`no_route`, `connect_timeout`…), las `local_*` responden al momento, sin llamar al backend, que no
está disponible desde hace X minutos, que no reintente hasta una hora dada y que haga la tarea él
mismo. Esas respuestas **no** se registran como delegación ni como fallo en el log de uso: van como
línea `skip` a `backend-breaker-events.jsonl`, junto a `enter`, `reenter` y `clear`.

Se recupera solo: al vencer la espera, la siguiente llamada va de verdad. Si conecta, el corte se
cierra; si no, vuelve a cortar con la espera doblada hasta el tope. Un sondeo bueno de
`local_status` o del panel también lo cierra, así que cuando vuelve la red no hay que reiniciar
nada. Mientras dura, los hooks de sugerencia (`Read`, shell, prompt) y el mod de lectura dejan de
proponer que delegues. El estado vive en `backend-breaker.json`, en la carpeta de datos, y lo
comparten el daemon y todos los procesos stdio de la máquina.

| Variable | Default | Qué hace |
|---|---|---|
| `LOCAL_DELEGATE_BACKEND_BREAKER` | `1` | `0` lo apaga |
| `LOCAL_DELEGATE_BACKEND_BREAKER_FAILURES` | `3` | fallos de conexión seguidos que abren el corte |
| `LOCAL_DELEGATE_BACKEND_BREAKER_S` | `60` | espera de la primera vez, en segundos |
| `LOCAL_DELEGATE_BACKEND_BREAKER_MAX_S` | `600` | tope de la espera: cada prueba fallida la dobla hasta aquí |

> **Qué cuenta:** solo los fallos de conexión. Un 5xx, un `capacity_or_load`, un plazo de lectura o
> un error del modelo dicen que el backend contesta: no cortan y ponen la racha a cero.

## Corte de turno remoto

Para la máquina cuyo backend es el de **otra** (la Mac contra la PC, `LOCAL_DELEGATE_TURN_URL`).
Si el daemon del turno de esa máquina **no responde**, eso no quiere decir que el backend esté
libre: la otra máquina puede estar usándolo. Desde el #577, en ese caso:

- Las operaciones siguen sin turno, como antes, pero **de una en una** en cada proceso: ya no van
  dos a la vez a un backend que puede estar ocupado. Con el daemon parado y el backend sano todo
  sigue funcionando, solo que en serie. Esperan en orden de llegada; una operación troceada larga
  suelta el sitio entre dos trozos si hay otra esperando y vuelve a la cola, y una espera en la que
  el sitio no cambia de manos durante `LOCAL_DELEGATE_QUEUE_MAX_WAIT_S` falla con «cola saturada».
- **La serie es por proceso, no por máquina**: Claude Code (por stdio) y el daemon que usa Claude
  Desktop son procesos distintos y cada uno lleva su propia fila, así que entre los dos pueden ir
  dos operaciones a la vez sin turno. El corte, en cambio, sí es de la máquina: lo comparten todos.
- Si una de ellas agota su plazo en el backend (un `read_timeout`, sea cual sea su clase; un 5xx al
  momento, como un 503 «cargando» o un modelo que no arranca, no cuenta), se abre el
  **corte de turno remoto**: durante la espera, las operaciones que irían sin turno (también las
  que ya esperaban su sitio) fallan al momento, sin llamar al backend, con un aviso de que el
  turno remoto no responde, de que el backend puede estar ocupado por otra máquina y de que
  reintentar ahora no sirve. Esas llamadas quedan en el log de uso con `ok: false`,
  `error: "remote_turn_unreachable"` y `remote_turn: "unreachable"`.
- El error de una llamada que fue sin turno y agotó su plazo lleva una nota que lo dice.
- Una llamada sin turno que sale bien, o un turno remoto concedido otra vez, cierra el corte. El
  estado vive en `remote-turn-cut.json` (y sus transiciones en `remote-turn-cut-events.jsonl`), en
  la carpeta de datos, y lo comparten todos los procesos de la máquina.

| Variable | Default | Qué hace |
|---|---|---|
| `LOCAL_DELEGATE_REMOTE_TURN_CUT` | `1` | `0` apaga el corte (la serie se queda) |
| `LOCAL_DELEGATE_REMOTE_TURN_CUT_FAILURES` | `1` | plazos agotados sin turno que abren el corte |
| `LOCAL_DELEGATE_REMOTE_TURN_CUT_S` | `120` | espera de la primera vez, en segundos |
| `LOCAL_DELEGATE_REMOTE_TURN_CUT_MAX_S` | `600` | tope de la espera: cada prueba fallida la dobla hasta aquí |

## Turno, afinidad y lentitud

Con un llama-swap **local** y su `config.yaml` legible (`LLAMASWAP_CONFIG` y el extra
`[llamaswap]`), el daemon reparte el backend por turno entre los modelos que chocan, aprovecha un
modelo ya cargado cuando hay una celda aprobada para la tool y marca las llamadas lentas. El detalle
está en [Architecture](Architecture.md#turno-afinidad-y-lentitud); aquí, lo que se ajusta.

| Variable | Default | Qué hace |
|---|---|---|
| `LOCAL_DELEGATE_TURN_MAX_S` | `600` | red de seguridad del turno: la primera de la cola se concede **forzada** si lleva estos segundos esperando **y** el daemon lleva otros tantos sin que empiece ni termine ninguna llamada al backend (el reloj se pone a cero con cada llamada que empieza o termina, y no corre mientras hay alguna en vuelo). Su evento lleva `turn: "forced"` |
| `LOCAL_DELEGATE_TURN_YIELD_S` | `120` | cesión entre trozos: si la primera de la cola lleva estos segundos esperando un modelo que choca con el de una operación que ya tiene el turno desde hace al menos lo mismo, esa operación lo suelta antes de su siguiente trozo y vuelve a pedirlo al final de la cola. Acota la espera de la primera de la cola a este tiempo más el trozo en curso, aunque la otra sea una delegación troceada de muchos minutos. Si cedió con la afinidad puesta, al volver se decide de nuevo. Coste: cuando dos operaciones largas chocan, como mucho una pareja de cargas de modelo cada este tiempo. Su evento lleva `turn_yields`. `0` lo desactiva (la espera depende entonces de la operación más larga) |
| `LOCAL_DELEGATE_TURN_LEASE_S` | `30` | turno de otra máquina (`/api/turn/*` del daemon, la Mac contra la PC): cuántos segundos dura un arrendamiento sin `acquire` ni latido. Al pasarlo, la operación remota sale de la cola o del turno y del panel, y lo que esperaba detrás sigue. El latido que pide el daemon es un tercio de esto, 5 s como mucho. Mínimo 3. Guía completa en [Remote backend](Remote-backend.md#turno-común-pcmac) |
| `LOCAL_DELEGATE_TURN_MAX_LEASES` | `16` | cuántos arrendamientos de turno de otras máquinas admite el daemon a la vez, 8 por máquina como mucho. Por encima responde `429` y el cliente espera y reintenta, sin saltarse la cola. Mínimo 1 |
| `LOCAL_DELEGATE_TURN_SERVER` | `on` | interruptor del endpoint de turno del daemon (`/api/turn/*`). Con `off` responde 404, como un daemon de una versión anterior, y las otras máquinas siguen sin turno, como hoy. Solo lo sirve el daemon, nunca la web de un proceso stdio. Exige un secreto: el token del puerto (`LOCAL_DELEGATE_WEB_TOKEN`) o la clave del backend (`LOCAL_DELEGATE_API_KEY`); sin ninguno responde `403` |
| `LOCAL_DELEGATE_TURN_URL` | `auto` | dónde pide turno un proceso cuyo backend es el de **otra** máquina (la Mac contra la PC), para entrar en la misma cola que las operaciones de esa máquina. `auto`: el daemon de la máquina del backend, con el mismo esquema y host que `LOCAL_DELEGATE_BASE_URL` y el puerto `LOCAL_DELEGATE_WEB_PORT`, solo si el backend no es de loopback **y su host es privado** (IP de loopback, de red local, de la tailnet `100.x` o `fd7a:…`; un nombre `.ts.net`, `.local`, `.lan`, `.home.arpa` o `.internal`; o un nombre corto sin puntos, sin resolver DNS); con un backend local o público no se hace **ninguna** petición y la clave no sale. `off`: nunca. Una URL (`http://host:puerto/`, sin ruta, consulta ni fragmento): ese daemon, hacia cualquier host y también con un backend en loopback (un túnel `ssh -L`), salvo que haya topología local, que manda; con `http://` hacia un host que no es privado avisa una vez y lo dice en `local_status`. Nunca se pide a sí mismo (loopback con su propio puerto web, o el mismo `daemon_id` que el `daemon.json` local). Si ese daemon no responde, es de una versión anterior o rechaza la credencial, la operación sigue sin turno, como antes, y el motivo va al evento (`remote_turn`) y, una vez, al log de errores; se recuerda 60 s (10 min si es de una versión anterior, o si no responde y nunca dio turno en ese proceso). La credencial es `LOCAL_DELEGATE_REMOTE_WEB_TOKEN` si existe y, si no, la clave del backend |
| `LOCAL_DELEGATE_CALL_MAX_S` | `1800` | plazo propio del daemon para **una** llamada a una tool, espera en cola incluida. Al pasarlo la llamada se cancela, quien la pidió recibe un error que dice por qué, y queda en el log con `ok: false`, `error: "cancelled"` y `cancel_reason: "deadline"`. Existe porque un cliente que se rinde (el plazo de Claude Code) no siempre se lo dice al daemon, que seguía trabajando sin dejar rastro. `0` lo desactiva |
| `LOCAL_DELEGATE_PROGRESS_INTERVAL_S` | `20` | cada cuántos segundos una llamada viva manda `notifications/progress` al cliente, con su fase: «esperando turno, puesto N», «esperando una plaza libre», «procesando el trozo k/N». Claude Code corta una tool que pasa 300 s sin respuesta ni progreso; con esto, una delegación en cola o en una inferencia larga ya no se corta mientras el daemon trabaja. Solo se manda si la petición trae `progressToken`. `0` lo desactiva |
| `LOCAL_DELEGATE_TURN_WAIT_NOTICE_S` | `60` | si una llamada esperó el turno común al menos estos segundos (`turn_wait_ms` en el log, sumando todas sus operaciones), su respuesta lleva un aviso `[local-delegate warning: …]`, junto a los demás avisos y antes de las líneas de ahorro, que dice cuánto esperó, que fue cola de otras delegaciones y no lentitud del modelo, y que agrupar las llamadas por tool lo reduce. En `local_extract` va dentro de `_local_delegate`: `turn_wait` (`seconds`, `notice`) y `warning` solo si no había otro aviso. No se añade a `local_classify` (su respuesta es la etiqueta exacta) ni a una respuesta de error (`[local-delegate error]`). Por debajo, la respuesta no cambia. `0` lo desactiva. Ver [Troubleshooting](Troubleshooting.md#una-delegación-espera-turno-esperando-turno-del-daemon) |
| `LOCAL_DELEGATE_QUEUE_MAX_WAIT_S` | `900` | cuánto aguanta quien espera turno o plaza **sin que la cola avance**: ninguna llamada al backend termina y ni el turno ni una plaza cambian de manos. No es la duración de la espera, así que una cola lenta que avanza no corta a nadie. Al pasarlo la llamada falla en el acto con «cola saturada…» (cuántas hay por delante y qué hacer) y `error: "queue_saturated"` en el log, en vez de gastar el plazo del cliente en la cola. Está por encima de `LOCAL_DELEGATE_TURN_MAX_S`, para que la red de seguridad del turno actúe antes, y por debajo de `LOCAL_DELEGATE_CALL_MAX_S`. Una llamada sola, sin cola, no espera nunca. `0` lo desactiva |
| `LOCAL_DELEGATE_AFFINITY_MARGIN_S` | `5` | afinidad: un modelo ya cargado solo cuenta como «cargado con margen» si le quedan al menos estos segundos de TTL (o tiene TTL 0, o una petición en vuelo) |
| `LOCAL_DELEGATE_SLOW_THRESHOLD` | `0.5` | una llamada es `slow` si genera a menos de esta fracción de la velocidad normal de su modelo (`pace_rel` < umbral) |
| `LLAMASWAP_CONFIG` | *(vacío)* | ruta del `config.yaml` de llama-swap. Sin ella no hay turno ni afinidad, y el daemon se comporta como antes |
| `LLAMASWAP_WATCH_CONFIG` | `0` | con el auto-arranque, `1` añade `-watch-config` al llama-swap que lanza el daemon, para que `llamaswap residency` vea la recarga |

> **Sin turno** (sin `LLAMASWAP_CONFIG`, sin PyYAML, YAML ilegible, router `matrix`, las dos
> sintaxis de grupos a la vez, una config que `load.go` rechazaría o un backend que no es local) el
> daemon va como siempre, y `local_status` y `doctor` dicen el motivo («Turno: no (…)»).
>
> La «velocidad normal» de un modelo es la mediana de `tok_s` de sus últimos 50 eventos correctos con
> 8 tokens de salida o más; hacen falta 10 para que haya referencia. Se siembra con el log de uso del
> mes en curso y del anterior la primera vez que hace falta. Estas variables, como las demás, se leen
> al arrancar.

## Daemon y web de métricas

`local-delegate serve` usa el host/puerto web para servir MCP en `/mcp` y dashboard en `/`.
En modo `stdio`, las mismas variables controlan únicamente la web embebida heredada.

| Variable | Default | Descripción |
|---|---|---|
| `LOCAL_DELEGATE_WEB` | `1` | `0` desactiva la web embebida del modo `stdio` |
| `LOCAL_DELEGATE_WEB_HOST` | `127.0.0.1` | Host de web/daemon. Vacía cuenta como no puesta (loopback), no como «todas las interfaces». Fuera de loopback exige `LOCAL_DELEGATE_WEB_TOKEN`: sin él, el daemon y el panel se niegan a escuchar. Admite IPv6, con o sin corchetes: `::1`, `::` |
| `LOCAL_DELEGATE_WEB_PORT` | `9393` | Puerto único de web/daemon |
| `LOCAL_DELEGATE_WEB_ALLOWED_HOSTS` | *(vacío)* | Nombres extra que el puerto admite en la cabecera `Host`, separados por comas. Por defecto solo `127.0.0.1`, `localhost`, `::1` y el propio `WEB_HOST`: un `Host` distinto recibe **421** (defensa contra el DNS rebinding). Añade aquí el nombre con el que llega un proxy delante (`tailscale serve`); `*` desactiva la comprobación. Ver [Daemon](Daemon.md#el-host-de-cada-petición) |
| `LOCAL_DELEGATE_WEB_TOKEN` | *(vacío)* | Token que exige **todo** el puerto del daemon: endpoint MCP, dashboard y `/api/*`. Vacío = el del almacén del sistema, que en loopback se genera solo si falta; fuera de loopback hay que tenerlo antes. Lo exige también la web que levanta un proceso `stdio` cuando el daemon no corre. Ver [Daemon](Daemon.md#autenticación-del-puerto) |
| `LOCAL_DELEGATE_CREDENTIAL_STORE` | *(vacío)* | Con `file`, el token del puerto se guarda en un fichero de la carpeta de datos y no se usa el almacén del sistema ni se toca la configuración de los clientes. Para contenedores y pruebas |
| `LOCAL_DELEGATE_REMOTE_WEB_TOKEN` | *(vacío)* | Token del puerto del daemon de la **otra** máquina (la del backend), para pedirle turno (`LOCAL_DELEGATE_TURN_URL`). Opcional: sin él se manda la clave del backend (`LOCAL_DELEGATE_API_KEY`), que ese daemon también acepta. En macOS, si falta, se lee del Llavero (servicio `local-delegate-remote-web-token`). Nunca se registra |
| `LOCAL_DELEGATE_WEB_SESSION_DAYS` | `365` | Cuánto dura la sesión del navegador tras entrar una vez con el token, renovándose en cada visita. Solo afecta al navegador: los clientes MCP y el CLI mandan el token en cada llamada. `0` desactiva la sesión y vuelve a pedir credenciales en cada petición. Ver [Daemon](Daemon.md#la-sesión-del-navegador) |

> Chart.js se sirve desde el propio paquete (`/vendor/chart.umd.min.js`), no desde un CDN: el
> panel funciona en una máquina sin salida a internet y no anuncia a nadie que estás mirando tus
> métricas. La tipografía también viaja en el paquete: el panel no pide nada a terceros.
> `LOCAL_DELEGATE_WEB_FONTS`, que apagaba las fuentes de Google del panel anterior, ya no tiene
> efecto y `doctor` avisa si sigue puesta.

## Log de uso

Por defecto el log rota por mes (`usage-YYYYMM.jsonl`, mes UTC) dentro de `LOG_DIR`. Si
fijas `LOCAL_DELEGATE_LOG`, ese archivo se usa tal cual y la rotación se desactiva
(compatibilidad con instalaciones que ya apuntaban a una ruta fija).

| Variable | Default | Descripción |
|---|---|---|
| `LOCAL_DELEGATE_LOG_DIR` | *(dir de datos de usuario)* | Directorio donde se escriben los `usage-YYYYMM.jsonl` rotados. Por defecto `platformdirs.user_data_dir("local-delegate")` (p. ej. `%LOCALAPPDATA%\local-delegate` en Windows) |
| `LOCAL_DELEGATE_LOG` | *(vacío = rotación activa)* | Si se fija, ruta de un `usage.jsonl` explícito sin rotar. El dashboard igual lo lee como fuente adicional aunque uses `LOG_DIR` para el resto |
| `LOCAL_DELEGATE_FEEDBACK` | `1` | `0` apaga la línea "leído server-side: N chars ≈ M tokens de Claude" que se anexa al resultado cuando `source=path`. En `local_extract` no se anexa al texto sino que viaja dentro de `_local_delegate` (ver abajo): pegarla rompería el JSON. En `local_describe_image` dice solo los bytes |

### Proyecto de cada fila: `project-salt`, `project-names.json` y `self-projects.json`

Cada fila del log lleva `caller_project` (hash con sal del directorio de proyecto de Claude Code) y
`caller_project_kind` (`self` u `other`), y cada evento de la telemetría de hooks, `project` y
`project_kind`. El panel los usa para la tarjeta «Por proyecto» y su filtro de proyecto; las
mediciones de `scripts/` apartan por defecto el propio repo (`self`). Detalle:
[Savings & metrics](Savings-and-metrics.md#por-proyecto). No hay variable de entorno; hay tres
ficheros en `LOG_DIR`:

| Fichero | Qué es |
|---|---|
| `project-salt` | La sal del hash: 64 hexadecimales aleatorios, con permisos solo del usuario. Se crea sola la primera vez, de forma atómica y sin pisar una válida; una vacía o inválida se repara. **Quien tenga el log y este fichero puede confirmar un nombre de proyecto por fuerza bruta**: no lo compartas junto a un log. Si se borra, se crea otra y los hashes nuevos ya no casan con los viejos |
| `project-names.json` | El mapa local que usa el panel para enseñar nombres: por hash, la carpeta codificada (`name`), el nombre legible (`label`, la última carpeta de la ruta real) y la ruta (`path`, si se conoce): `{"version": 2, "names": {"<hash>": {"name", "label", "path"}}}`. Se escribe solo al calcular cada hash (con cerrojo y reemplazo atómico) y las filas viejas se nombran la primera vez que el panel las ve. Tope de 1000 proyectos y 2 MiB; ausente o corrupto, el panel enseña «Proyecto sin nombre». **Nunca sale de la máquina**: no lo compartas junto a un log. Borrarlo es seguro: se rehace |
| `self-projects.json` | Opcional, solo para las mediciones de `scripts/`. Otros proyectos que cuentan como propios, además de `local-delegate`: `{"names": ["mi-clon", "D:\\trabajo\\mi-fork"]}` |

Reglas de `self-projects.json`:

- **Forma**: un objeto JSON con `names`, una lista de textos (nombres o rutas). Un fichero ausente,
  ilegible, con otra forma o de más de **64 KiB** equivale a una lista vacía, sin error. Se ignoran
  las entradas que no son texto y las que, normalizadas, tienen menos de 3 caracteres
  alfanuméricos.
- **Normalización**: la entrada y el nombre del directorio de proyecto se normalizan igual: todo
  carácter fuera de `[A-Za-z0-9]` en ASCII (también `ñ` y las vocales con tilde) pasa a `-`, y todo
  a minúsculas (`Diseño` → `dise-o`).
- **Coincidencia por tramos**, no por subcadena: la entrada tiene que aparecer entera, entre
  guiones o en un extremo del nombre. `app` no marca `webapp` ni `happy`, pero sí `D--work-app`.
  **Mejor una ruta completa** que un nombre suelto: casa con ese directorio, sus subdirectorios y
  sus worktrees, y con nada más.
- **Reinicia el daemon tras editarla**: cada proceso la lee una vez y la guarda, así que el daemon
  no ve el cambio hasta que arranca de nuevo.
- **Solo afecta a lo nuevo**: una fila o una entrada del relleno ya selladas no cambian de tipo. Lo
  que se resuelve al medir (los eventos de hooks anteriores a este cambio, las sesiones de
  `measure_plugin_adoption.py`) usa la lista de ese momento.
- **Todos con el mismo `LOG_DIR`**: el daemon, el servidor stdio, los hooks, `recompute-cost` y los
  scripts leen la sal y la lista de su `LOG_DIR`. Si `LOCAL_DELEGATE_LOG_DIR` se define en el
  lanzador de Claude Code y no en el daemon, o al revés, la sal y la lista difieren entre filas y
  eventos.

## Coste equivalente

El equivalente a precio de API y el bloque de cuota (ver
[Savings & metrics](Savings-and-metrics.md#coste-equivalente-a-precio-de-api)) tienen una sola
variable:

| Variable | Default | Descripción |
|---|---|---|
| `LOCAL_DELEGATE_COST_FALLBACK` | *(vacío = `claude-opus-5-5` en subagente)* | Con qué modelo e hilo se valora una delegación a la que no se le pudo atribuir modelo: `modelo` o `modelo:main\|subagent` (con solo `modelo`, el hilo es `subagent`). Gana al valor declarado. Un valor que no se entiende, o un modelo que no está en la tabla de precios, no rompe nada: se usa el declarado y el panel lo dice. El rótulo de la barra de cobertura nombra siempre el respaldo en uso |

El **plazo** con que se rellenan las delegaciones a posteriori no es una variable de
local-delegate: es `cleanupPeriodDays` de `~/.claude/settings.json`, el plazo al que Claude Code
borra los transcripts (30 días si no está puesto). `local-delegate recompute-cost` lo lee y lo
guarda en `cost-aggregates.json`, y el panel y `doctor` usan ese valor guardado: el daemon nunca
abre `~/.claude`. Tampoco hay variable para `N`: sale del relleno, de la mediana de su grupo o del
valor declarado de su hilo, en ese orden.

## Parámetros del backend por rol

Cada petición al backend lleva solo lo que arma la tool: `model`, `messages`, `max_tokens`,
`temperature`, `stream` y, en `local_extract`, `response_format`. Para ajustar el muestreo o
encender el razonamiento sin tocar código hay **parámetros por rol** (`mechanical`, `long`, `code`,
`vision`), sacados de una lista cerrada y validados por tipo y rango. Las tools MCP no ganan ningún
argumento: el modelo que delega no puede fijar nada de esto.

### El fichero y el subcomando

Se guardan en `backend-params.json`, dentro de `LOCAL_DELEGATE_LOG_DIR` (el mismo directorio de los
`usage-YYYYMM.jsonl`), con este esquema:

```json
{"version": 1, "roles": {"code": {"top_k": 20, "temperature": 0.3}}}
```

Se edita con `local-delegate backend-params`, no a mano:

```bash
local-delegate backend-params show            # ruta del fichero y, por rol, valor, origen y avisos
local-delegate backend-params show --json     # lo mismo en JSON
local-delegate backend-params set code top_k 20
local-delegate backend-params unset code top_k
local-delegate backend-params reset code      # vacía el rol; sin rol, vacía todos
```

- `set <rol> <clave> <valor>` valida el rol, la clave, el tipo y el rango **antes** de escribir.
  Si algo no vale, sale con código **2**, dice el motivo (rol y clave, nunca el valor) y no toca el
  fichero. Si todo va bien, sale con **0** y confirma `<rol>.<clave> guardado en <ruta>`.
  `enable_thinking` acepta `on`/`off`/`true`/`false`.
- `unset <rol> <clave>` quita una clave; una clave que no está no es error.
- `reset [<rol>]` vacía un rol entero, o todos, **sin preguntar**: también se lleva
  `enable_thinking` y el presupuesto de razonamiento.
- `show` imprime `Fichero: <ruta>` y luego solo los roles con valores o avisos, una línea por clave
  con `clave = valor  (fichero|variable)`. Sin nada configurado dice «sin parámetros».
  `show --json` da `{"file": …, "roles": [{"role", "params": [{"key", "value", "source"}],
  "warnings": [{"code", "key"}]}]}`, con los cuatro roles siempre.
- La escritura es atómica (fichero temporal en el mismo directorio y `os.replace`) bajo el cerrojo
  `backend-params.json.lock`: una escritura que falla a medias deja el fichero anterior como
  estaba, y dos `set` a la vez no se pisan.

Al leerlo, el producto nunca falla por el fichero:

- ausente, vacío o con `{"version": 1, "roles": {}}`: sin parámetros;
- JSON ilegible, `version` distinta de 1 o más de 64 KB: se ignora **entero**, con aviso. `set` no
  lo sobrescribe (así no se pierde a ciegas una edición a mano): arréglalo o bórralo antes;
- un rol desconocido se quita con aviso;
- una clave no permitida, de tipo equivocado o fuera de rango se quita **sola**, con un aviso que
  nombra el rol y la clave pero **nunca el valor**; el resto del rol se aplica.

`doctor` muestra en su cabecera, debajo de las líneas de idioma, la ruta del fichero, los
parámetros de cada rol (los que vienen de la variable, con la marca `(variable)`) y sus avisos.
`local_status`, debajo de la línea de `vision`, muestra `Parámetros por rol: <ruta>` y una línea
por rol con parámetros (`  <rol>: clave=valor (fichero|variable), …`, los booleanos como
`on`/`off`), con sus avisos debajo. Sin nada configurado, ninguno de los dos añade líneas.

### Override puntual: `LOCAL_DELEGATE_BACKEND_PARAMS`

| Variable | Default | Descripción |
|---|---|---|
| `LOCAL_DELEGATE_BACKEND_PARAMS` | *(vacío)* | Override puntual del fichero, clave a clave, con el formato `rol.clave=valor;…` (p. ej. `code.top_k=20;mechanical.temperature=0.5`). Hasta 2048 caracteres; más larga se ignora entera, con aviso |

La gramática:

- se separa por `;` y se descartan los trozos vacíos (un `;` final o `;;` no avisan);
- se quitan los espacios alrededor de cada trozo, de la clave y del valor;
- se parte por el **primer** `=` y, a la izquierda, por el **primer** `.`;
- un trozo sin `=`, con un segundo `=` o sin `.` está mal formado: se quita solo ese, con aviso;
- si una clave se repite en el mismo rol, gana la última, con aviso;
- los valores siguen las reglas de `set` (un número que da infinito, como `1e400`, se rechaza).

### Claves permitidas

Solo estas 21 claves. Los rangos son los de llama.cpp b10909, pero **más estrictos**: se rechaza lo
que el servidor recortaría en silencio. Ningún número puede ser `NaN` ni `±Infinity`, y un booleano
JSON no cuenta como número.

| Grupo | Clave | Tipo | Rango aceptado | Destino en el cuerpo |
| --- | --- | --- | --- | --- |
| muestreo | `temperature` | float | ≥ 0 | raíz |
| muestreo | `top_k` | int | ≥ 0 (0 = apagado) | raíz |
| muestreo | `top_p` | float | 0–1 | raíz |
| muestreo | `min_p` | float | 0–1 | raíz |
| muestreo | `typical_p` | float | 0–1 | raíz |
| muestreo | `repeat_penalty` | float | finito | raíz |
| muestreo | `repeat_last_n` | int | 0–2³¹−1 | raíz |
| muestreo | `presence_penalty` | float | finito | raíz |
| muestreo | `frequency_penalty` | float | finito | raíz |
| muestreo | `dry_multiplier` | float | finito | raíz |
| muestreo | `dry_base` | float | ≥ 1 | raíz |
| muestreo | `dry_allowed_length` | int | 0–2³¹−1 | raíz |
| muestreo | `dry_penalty_last_n` | int | 0–2³¹−1 | raíz |
| muestreo | `xtc_probability` | float | 0–1 | raíz |
| muestreo | `xtc_threshold` | float | 0–1 | raíz |
| muestreo | `mirostat` | int | 0, 1 o 2 | raíz |
| muestreo | `mirostat_tau` | float | finito | raíz |
| muestreo | `mirostat_eta` | float | finito | raíz |
| razonamiento | `enable_thinking` | bool (`set` y la variable aceptan `on`/`off`/`true`/`false`) | — | `chat_template_kwargs.enable_thinking` |
| razonamiento | `reasoning_budget_tokens` | int | **1–8192** | raíz (más la suma al tope) |
| razonamiento | `reasoning_effort` | enum | `minimal`, `low`, `medium`, `high`, `xhigh`, `max` | raíz |

El techo de 8192 del presupuesto es una elección conservadora, no un límite técnico: coincide con el
contexto del modelo más pequeño del catálogo (`gemma3-4b`, `--ctx-size 8192`), y en las pruebas en
vivo bastaron entre 100 y 700 tokens. El mínimo es 1 porque un presupuesto de 0 cierra el
razonamiento en el acto.

### Claves reservadas

Ninguna de estas se puede configurar, ni por fichero, ni por variable, ni con `set`. El cuerpo nunca
lleva una clave reservada que no haya puesto el producto.

| Grupo | Claves |
| --- | --- |
| contrato de la tool | `model`, `messages`, `stream`, `stream_options`, `max_tokens`, `max_completion_tokens`, `n_predict`, `response_format`, `json_schema`, `grammar`, `tools`, `tool_choice`, `functions`, `function_call`, `n`, `n_cmpl`, `stop`, `logprobs`, `n_probs`, `response_fields` |
| servidor | `cache_prompt`, `id_slot`, `n_keep`, `samplers`, `seed` |
| razonamiento en crudo | `chat_template_kwargs`, `reasoning_format` |

Tampoco se aceptan, por ahora, las claves aplazadas: `dry_sequence_breakers`, `top_n_sigma`,
`dynatemp_range`, `dynatemp_exponent`, `min_keep`, `adaptive_target`, `adaptive_decay`,
`reasoning_budget_message` y `reasoning_control`. Para ajustar modelo a modelo, en vez de rol a rol,
está `filters.setParams` de llama-swap.

### Precedencia y fusión

Para cada rol y cada clave, el valor efectivo sale de, en este orden:
**`LOCAL_DELEGATE_BACKEND_PARAMS` > `backend-params.json` > valor propio de la tool**. La variable
pisa clave a clave: una clave que solo está en el fichero se mantiene. Hoy la tool solo tiene valor
propio para `temperature` (`local_classify` y `local_extract` 0, `local_boilerplate` 0,1 y las demás
0,2): configurada en un rol, la temperatura pisa la de **todas** las tools que corren con ese rol.

El cuerpo de cada llamada al backend se arma en tres capas, de abajo arriba:

1. **Base de la tool**: su `temperature` y su `max_tokens`.
2. **Parámetros del rol**: van encima y pueden pisar `temperature`. El presupuesto de razonamiento
   **se suma** al `max_tokens` de la tool, nunca lo sustituye.
3. **Claves de contrato** (`model`, `messages`, `stream`, `response_format` y las demás reservadas
   que ponga el producto): van encima de todo y nunca se pisan.

Los parámetros se resuelven **una vez por operación**, con el rol de origen, y viajan iguales a
todas sus llamadas: cada trozo, cada paso de map/reduce, la reducción, los reintentos y el
**respaldo**. Si la afinidad o el respaldo mandan la operación a otro modelo, sigue llevando los
parámetros de su rol de origen, no los del rol de ese modelo.

Dos casos aparte:

- `local_delegate` con `model=…` explícito no lleva **ningún** parámetro de rol; sin modelo
  explícito usa los de `mechanical`.
- Si el backend rechaza una llamada con parámetros (HTTP 400), se reintenta **una vez** sin ellos
  (con la `temperature` y el `max_tokens` de la tool, sin presupuesto, y con `response_format` si lo
  había), antes del reintento sin schema de `LOCAL_DELEGATE_JSON_SCHEMA=auto`. Si así funciona, el
  resto de la operación va sin parámetros y el log lo marca con `backend_params_rejected`. Si
  también falla sin ellos, la culpa no era de los parámetros: no se marca nada y se sigue el flujo
  de siempre, con los parámetros. Esa prueba se hace una sola vez por operación.

### Qué rol usa cada tool

| Tool | Rol |
| --- | --- |
| `local_classify` | `mechanical` |
| `local_summarize`, `local_extract`, `local_lint_summary`, `local_translate` | `mechanical` o `long`, **según el tamaño de la entrada**: por encima de `LOCAL_DELEGATE_LONG_INPUT_CHARS` (6000), `long`. En `local_extract` y `local_summarize`, también `long` una entrada más pequeña que trae una tabla (`LOCAL_DELEGATE_EXTRACT_TABLE_LONG`, `LOCAL_DELEGATE_SUMMARIZE_TABLE_LONG`, `role_reason`) |
| `local_commit_msg`, `local_explain_code`, `local_boilerplate` | `code` |
| `local_describe_image` | `vision` |
| `local_delegate` | `mechanical` (sin modelo explícito; con él, ninguno) |

Ojo con las cuatro que cambian de rol: un `local_summarize` corto usa los parámetros de
`mechanical` y uno largo los de `long`. Si quieres el mismo ajuste en las dos, ponlo en los dos
roles.

### Valores de modelo

Un modelo que **razona siempre** trae sus propios valores, por debajo del fichero y de la variable
(clave a clave). Hoy solo `inkling2-mini`, el modelo por defecto de `code`:

| Clave | Valor | Por qué |
|---|---|---|
| `enable_thinking` | `on` | razona aunque se le pida que no |
| `reasoning_budget_tokens` | `4096` | el máximo medido al explicar código (mediana 2 156): se suma al tope de la tool |
| `reasoning_effort` | `minimal` | acierta lo mismo que `low` y tarda igual |
| `temperature` | `1.0` | el muestreo con el que se midió (10 de 11 al explicar código), por encima del 0,1–0,2 de las tools |

- `backend-params show`, `doctor` y `local_status` los muestran con origen **modelo**; el panel
  también.
- Viajan con el **modelo destino** de cada llamada: si `code` salta al respaldo, el otro modelo no
  los recibe; si un rol sin valores (p. ej. `long`) salta a `inkling2-mini`, o `local_delegate` lo
  pide por nombre, sí.
- Se **pisan**, no se borran: `local-delegate backend-params set code temperature 0.2` manda ese
  valor y el resto sigue. Con `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b` no viaja ninguno.
- Un modelo que razona siempre **no se manda sin razonamiento** cuando la llamada no cabe en el
  contexto (mandar `enable_thinking: false` no lo pararía y solo quitaría el presupuesto del tope),
  tampoco con el contexto estimado de 8 192 de una máquina sin la config de llama-swap.
- Si aun así se queda sin tope razonando, la tool devuelve el error de configuración
  («agotó `max_tokens` razonando»), nunca un texto vacío como éxito, y no salta al respaldo.
- Explicar código con Inkling tarda unos 40 s por llamada (unas 4 veces lo de Qwen3.6). Su entrada
  de llama-swap, con llama.cpp ≥ b12828: `--jinja --reasoning-format deepseek --reasoning-effort
  minimal --reasoning-budget 4096 --temp 1.0 --top-p 1.0 --top-k 0 --min-p 0.0`.

### Razonamiento

El razonamiento se enciende con `enable_thinking` **y** un `reasoning_budget_tokens` en el mismo
rol. Primero el presupuesto, luego el interruptor (para `code` con Qwen3.6, no menos de 4096: ver
[Presupuesto mínimo para el rol `code`](#presupuesto-mínimo-para-el-rol-code)):

```bash
local-delegate backend-params set code reasoning_budget_tokens 4096
local-delegate backend-params set code enable_thinking on
```

- `set <rol> enable_thinking on` sin presupuesto se rechaza (código 2). También se rechaza
  `unset <rol> reasoning_budget_tokens` mientras `enable_thinking` siga encendido en el fichero
  (antes, `unset <rol> enable_thinking`). `reset` sí vacía el rol entero sin exigir nada.
- Si la combinación sin presupuesto llega por un fichero editado a mano o por la variable,
  `enable_thinking` se ignora en ese rol, con aviso.
- Con el razonamiento encendido, cada llamada lleva `chat_template_kwargs: {"enable_thinking": true}`,
  `reasoning_budget_tokens` y `max_tokens = tope de la tool + presupuesto`. Así el razonamiento no
  se come la respuesta: el presupuesto **se suma** al tope.
- `enable_thinking off` manda `chat_template_kwargs: {"enable_thinking": false}` y no toca
  `max_tokens`.

**`reasoning_effort` solo no enciende el razonamiento.** Va en la raíz del cuerpo y llama.cpp lo
pasa a la plantilla como variable, pero con los modelos de referencia, servidos con
`--reasoning off`, no vence a ese flag: lo que lo vence es `enable_thinking: true`. Úsalo solo
junto con `enable_thinking` y presupuesto.

*Medido el 2026-10-20:* con `gemma4-26b-a4b`, presupuesto de 256 tokens y dos casos del corpus,
`off` no razonó y `low` y `high` razonaron casi lo mismo (937 y 937 caracteres en un caso, 812 y
809 en el otro): no hubo diferencia medible entre niveles. No cuentes con que `low` y `high` den
resultados distintos; lo que enciende y acota el razonamiento es `enable_thinking` con su presupuesto.

**El razonamiento tiene que caber en el contexto del modelo.** Antes de cada llamada con el
razonamiento encendido se estima si cabe:

```text
ceil((caracteres del sistema + caracteres de la entrada) × 2 / 4) + max_tokens de la tool + presupuesto ≤ n_ctx
```

Se cuenta a 2 caracteres por token, no a 4, porque en código y en español la densidad llega al
doble. Si no cabe, **esa llamada** va sin razonamiento (`enable_thinking: false` y el `max_tokens`
de la tool, sin presupuesto), con el resto de parámetros del rol, y el log marca
`reasoning_skipped: "context"`. La entrada no se recorta. El `n_ctx` de cada modelo se lee de
`--ctx-size`/`-c` en la config de llama-swap (también `--ctx-size=N`; desde la 0.52.0, #654, con el
mismo lector del `cmd` que la ruta del GGUF, que entiende comillas, y los tipos de caché); si no se puede (sin el extra `[llamaswap]`, sin config
o sin el modelo en ella), se usa un estimado de **8192** y `doctor` y `local_status` lo avisan. El rol
`vision` queda fuera de la comprobación: su entrada es una imagen. `set` avisa, sin rechazar, si el
tope de entrada del rol (`LOCAL_DELEGATE_MAX_CHARS_<ROL>`) en tokens más
`LOCAL_DELEGATE_CHUNK_MAX_TOKENS` más el presupuesto pasa del contexto del modelo del rol; `show`,
`doctor` y `local_status` repiten el aviso.

**Qwen y el razonamiento sin etiquetas.** Con Qwen, el razonamiento que pasa del presupuesto puede
colarse en la respuesta sin etiquetas `<think>`: el producto no lo puede quitar ni contar, así que
`reasoning_chars` del log no lo incluye. Solo cuenta lo que llega en `reasoning_content` o entre
etiquetas `<think>`. Con un presupuesto pequeño pasa además que la respuesta se corta: en la prueba
en vivo, Qwen3.6 en el rol `code` con 256 tokens gastó el presupuesto, siguió razonando dentro de la
respuesta y llegó a `max_tokens` (`finish_reason: length`). Si das al rol `code` un presupuesto
bajo, comprueba en el log que sus eventos no salen con `truncated_out: true`; si salen, súbelo.

#### Presupuesto mínimo para el rol `code`

*Medido el 2026-10-21* con `qwen36-35b-a3b` (Qwen3.6, llama.cpp b10909, `--ctx-size 16384`),
llama-swap v255 y local-delegate 0.38.0, contra el daemon real: las tres tools del rol
(`local_explain_code`, `local_commit_msg`, `local_boilerplate`) sobre cinco entradas del propio
repo, tres repeticiones por celda. Una llamada cuenta como válida si el log dice `finish_reason:
stop` sin `truncated_out` **y** pasa un control objetivo (commit con primera línea convencional, el
código generado se analiza sin error, la explicación nombra funciones del fichero, sin razonamiento
colado en la respuesta). Criterio fijado antes de medir: el mínimo es el menor presupuesto con las
15 llamadas válidas.

| Presupuesto | Válidas | Truncadas | Latencia mediana | Latencia máxima |
| --- | --- | --- | --- | --- |
| sin razonamiento | 15/15 | 0 | 8 s | 28 s |
| 256 | 8/15 | 6 | 15 s | 39 s |
| 512 | 8/15 | 6 | 19 s | 43 s |
| 1024 | 5/15 | 10 | 37 s | 54 s |
| 2048 | 14/15 | 1 | 48 s | 75 s |
| 4096 | 15/15 | 0 | 53 s | 91 s |

- **Mínimo recomendable: 4096.** Por debajo, Qwen gasta el presupuesto, sigue razonando dentro de
  la respuesta visible (a veces con un `</think>` suelto o frases como «Let's count characters…») y
  se come el tope: la respuesta sale cortada o no sirve. Subir de 256 a 1024 **no** mejora; 2048
  casi llega (falló una de tres en `local_boilerplate`).
- **Sin razonamiento, las 15 fueron válidas y unas 6 veces más rápidas.** Para estas tools el
  razonamiento no aportó nada medible con este modelo: si no lo necesitas, deja `code` sin
  `enable_thinking`. Si lo enciendes, ponle 4096 y cuenta con unos 50 s por llamada.
- 4096 cabe en los 16384 de contexto de ese modelo con los topes por defecto (`set` no avisa),
  pero con entradas cercanas al tope del rol (20000 caracteres) la comprobación por llamada puede
  mandar esa llamada sin razonamiento (`reasoning_skipped: "context"` en el log).
- Las cifras son de una sola PC y una tanda; el control objetivo no juzga si la explicación o el
  mensaje son buenos, solo si están completos y en forma.
- Con otro modelo o versión de llama.cpp el mínimo puede cambiar: repite la medición con el script
  de la evidencia (`.sdd/changes/backlog-minor-leftovers/evidence/L5/run_budget.py` en el repo).

### Dónde se aplica y cuándo cambia

- **El fichero no exige reiniciar nada**: se relee al empezar cada operación (con una caché que se
  invalida cuando el fichero cambia), así que un `set` vale desde la llamada siguiente del daemon.
- **La variable sí exige reiniciar el daemon**: el daemon ve el entorno con el que arrancó.
  `backend-params show` y `doctor` leen la variable de **tu** shell, que puede no ser la del daemon;
  `doctor` lo avisa cuando la encuentra definida.
- **La configuración es de cada máquina que delega**, no del backend: una Mac que delega en la GPU
  de la PC usa su propio `backend-params.json`. En una máquina sin la config de llama-swap, como la
  Mac, el contexto de cada modelo es el estimado de 8192, así que los roles cuyo modelo tiene más
  contexto se saltarán el razonamiento antes de lo necesario.

### Antes de dar por bueno un cambio

Un cambio de temperatura (o de cualquier parámetro de muestreo o de razonamiento) se mide con el
benchmark de afinidad (`local-delegate benchmark` sobre el corpus
`benchmarks/afinidad-2026-10/cases.json`, ver [Backend versions](Backend-versions.md)) **antes** de darlo por bueno: a ojo no se ve si un
resumen mejoró o empeoró. El benchmark no aplica `backend-params.json` ni la variable, pero apunta en
los metadatos de la corrida qué claves había activas en cada rol; para medir razonamiento usa sus
opciones `--reasoning-effort` y `--reasoning-budget`.

## `local_extract` — JSON con schema

| Variable | Default | Descripción |
|---|---|---|
| `LOCAL_DELEGATE_JSON_SCHEMA` | `auto` | `auto` pide `response_format` con schema y cae a modo libre si el backend responde 400; `on` lo exige (propaga el error); `off` nunca lo pide |

Desde la migración al SDK `mcp` 2.x, `local_extract` devuelve **un objeto validado**, no una cadena
con JSON dentro: quien llama ya no tiene que parsearlo. Las claves son exactamente las pedidas; lo
que no es dato viaja bajo la clave reservada `_local_delegate` para no ensuciar el resto:

```jsonc
// normal
{ "host": "127.0.0.1", "port": "9393" }

// salida truncada en un trozo (`max_tokens`): puede faltar algún campo
{ "host": "127.0.0.1", "_local_delegate": { "truncated": true, "warning": "…" } }

// leída de un `path`: el dato de ahorro va aquí, NO pegado al texto (rompería el JSON)
{ "host": "127.0.0.1", "_local_delegate": { "read_server_side": { "chars": 2848, "approx_tokens": 712 } } }

// respondió un modelo de respaldo
{ "host": "127.0.0.1", "_local_delegate": { "fallback": { "answered_by": "…", "instead_of": "…", "reason": "http_500", "class": "model" } } }

// el modelo no devolvió JSON, o el backend falló
{ "_local_delegate": { "error": "response is not parseable as JSON", "raw": "…" } }

// documento troceado con campos sin valor en todos los trozos (desde la 0.44.2, #473):
// ese `null` significa «no visto», no «no existe»
{ "host": "127.0.0.1", "port": null, "_local_delegate": { "chunked": { "pieces": 3, "null_fields": ["port"], "notice": "…" }, "warning": "…" } }

// entrada pequeña con tabla (#586): fue al rol `long` por la tabla, no por el tamaño;
// también en una respuesta con `error`/`raw`, y nunca en `warning`; `format` (#650) es el que
// vio el detector: html, aria, markdown, csv o tsv
{ "seats": "5", "_local_delegate": { "role_reason": { "role": "long", "reason": "table", "format": "csv", "notice": "…" } } }
```

`role_reason` solo aparece si la regla de la tabla subió el rol: no con una entrada que ya iba a
`long` por tamaño, ni sin tabla, ni con `LOCAL_DELEGATE_EXTRACT_TABLE_LONG=0`. Puede ir junto a
`fallback`: `role_reason.role` es el rol decidido y `fallback.answered_by`, quien respondió (con la
regla, el modelo de `code` si falla el largo). La regla la decide el proceso MCP de cada cliente:
una máquina remota con esta versión también sube sus tablas y provoca el cambio de modelo en el
backend compartido, así que el interruptor se pone en el entorno de cada cliente.

`chunked` solo aparece si hubo troceo y algún campo quedó `null`; `warning` lleva su aviso si no
había ya uno de truncado. Además, un campo que el paso final de combinación deja `null` toma el
primer valor no nulo de los trozos, en orden, sin llamar al modelo. Las demás claves no cambian.

**Contrato desde la 0.36.0 (REQ-010, cambio incompatible).** Las subclaves y los marcadores pasan a
inglés y **no dependen del idioma** (`LOCAL_DELEGATE_LANG`); el texto que va dentro (`warning`,
`error` y lo que sigue a un marcador) sí sale en el idioma del proceso servidor. Se emite solo la
forma nueva:

| Hasta la 0.35 | Desde la 0.36.0 |
|---|---|
| `truncado` | `truncated` |
| `aviso` | `warning` |
| `leido_server_side.{chars, tokens_aprox}` | `read_server_side.{chars, approx_tokens}` |
| `respaldo.{respondio, en_lugar_de, motivo, clase}` | `fallback.{answered_by, instead_of, reason, class}` |
| `crudo` | `raw` |
| `[local-delegate aviso: …]` | `[local-delegate warning: …]` |
| `[local-delegate respaldo: …]` | `[local-delegate fallback: …]` |
| `[local-delegate: entrada truncada — …]` | `[local-delegate: input truncated — …]` |
| `[local-delegate error]` | sin cambio |

`truncated`/`warning` significan desde la 0.36.0 **«salida truncada en un trozo»**: `local_extract`
lee la entrada entera y la trocea si no cabe, y las dos claves dicen que alguna llamada acabó por
`max_tokens`, así que puede faltar algún campo. El motivo `reason` de un salto por enfriamiento es el
valor de máquina `cooldown` (antes, «en enfriamiento»).

> El tercer caso es el que corrige la 0.13.1. Hasta la 0.13.0, la línea de ahorro se anexaba al
> texto también en esta tool, y como aquí el resultado **se parsea**, convertía un JSON perfecto en
> uno imparseable: `local_extract(path=…)` devolvía siempre `_local_delegate.error`, justo en el modo
> que ahorra contexto. Ningún test lo vio porque todos usaban `text=`.

## Seguridad — raíces permitidas

| Variable | Default | Descripción |
|---|---|---|
| `LOCAL_DELEGATE_ALLOWED_DIRS` | *(vacío = sin restricción adicional)* | Lista de directorios raíz separados por `;`. Cualquier `path` o `target` fuera de todos ellos se rechaza con un error que lista las raíces permitidas. Vacía no restringe nada **más** que la lista de rutas protegidas de abajo, que se aplica siempre |
| `LOCAL_DELEGATE_DENY_PATHS` | *(vacío)* | Rutas extra, ficheros o carpetas separados por `;`, que las tools no leen ni escriben. Se suman a la lista base; no la sustituyen |

### Rutas protegidas (siempre activas)

Las tools leen `path` y escriben `target` desde el servidor, fuera de los diálogos de permisos de
Claude Code. Como lo normal es permitirlas con comodín, una instrucción escondida en cualquier
fichero que el modelo lea podría pedir un `local_summarize` de una credencial o un
`local_boilerplate` que deje un script de arranque. Por eso, haya o no `ALLOWED_DIRS`, estas rutas
se rechazan **antes** de leer nada o de llamar al modelo, con un error que dice qué tipo de ruta
protegida es y qué regla saltó.

La comparación se hace sobre la ruta tal cual y sobre la ruta con enlaces simbólicos y *junctions*
resueltos, y en Windows y macOS sin distinguir mayúsculas. Los hooks de lectura usan la misma lista:
un fichero protegido no se bloquea para `Read` ni se manda a `local_summarize`, que lo rechazaría.

**Credenciales** (ni lectura ni escritura):

- Bajo el HOME: `.ssh/`, `.aws/`, `.gnupg/`, `.azure/`, `.kube/`, `.docker/config.json`,
  `.config/gh/`, `.config/hub`, `.config/gcloud/`, `.config/git/credentials`,
  `.cargo/credentials(.toml)`, `.terraform.d/credentials.tfrc.json`, `.pgpass`, `.vault-token`,
  `.m2/settings.xml`, `.gem/credentials`, `.claude/.credentials.json`, `.codex/auth.json` y, en
  Windows, `%APPDATA%\GitHub CLI\` y `%APPDATA%\gcloud\`.
- Por nombre, en cualquier carpeta: `.env` y `.env.*`, `.envrc`, las claves SSH por su nombre
  exacto (`id_rsa`, `id_dsa`, `id_ecdsa`, `id_ed25519` y sus `id_rsa.*`; `id_rsa_parser.py` no es
  una clave), `*.pem`, `*.key`, `*.p12`, `*.pfx`, `.npmrc`, `.pypirc`, `.netrc`, `_netrc`,
  `.git-credentials`, `.claude.json` (y sus `.backup*`) y `claude_desktop_config.json` (y sus
  copias), que lleva el token del daemon escrito literal.
- Excepciones por nombre: las plantillas `*.example`, `*.sample`, `*.template` y `.env.dist`, y
  las claves públicas `id_*.pub` fuera de `~/.ssh`.
- Ojo con `*.pem` y `*.key`: también bloquean los certificados y claves de prueba de un repo
  (*fixtures*). Si necesitas uno, léelo tú.

**Rutas de red y de dispositivo en Windows** (ni lectura ni escritura): cualquier ruta UNC o de
dispositivo (`\\servidor\recurso`, `\\?\UNC\…`, `\\.\…`). `\\localhost\C$\…` llega a cualquier
fichero local con un nombre que ninguna otra regla reconoce, y abrir una ruta de otro equipo le
entrega el hash NTLM del usuario. Solo se admiten dentro de `LOCAL_DELEGATE_ALLOWED_DIRS`. Las
formas `\\?\C:\…` y `\\.\C:\…` de una unidad local se tratan como `C:\…`.

**Arranque automático y configuración que ejecuta código** (solo escritura; leerlos sí se puede):

- Carpetas de inicio de Windows (`%APPDATA%` y `%PROGRAMDATA%` `\Microsoft\Windows\Start
  Menu\Programs\Startup`), `~/Library/LaunchAgents`, `/Library/LaunchAgents`,
  `/Library/LaunchDaemons`, `~/.config/autostart`, `/etc/xdg/autostart` y `~/.config/systemd/user`.
- Ficheros de arranque de shell en el HOME: `.bashrc`, `.bash_profile`, `.bash_login`,
  `.bash_logout`, `.profile`, `.zshrc`, `.zprofile`, `.zshenv`, `.zlogin`, `.zlogout` y
  `~/.config/fish/`; y los perfiles de PowerShell (`*profile.ps1` dentro de una carpeta
  `PowerShell` o `WindowsPowerShell`, también con Documentos en OneDrive).
- Git: `~/.gitconfig`, `~/.config/git/config` y, en cualquier repo, toda carpeta `hooks/` por
  debajo de `.git/` (también `.git/modules/<sub>/hooks/`) y todo `config` o `config.worktree` por
  debajo de `.git/` (`.git/config`, `.git/modules/<sub>/config`, `.git/worktrees/<w>/config.worktree`):
  sus `core.hooksPath`, `core.fsmonitor` o alias con `!` hacen que git ejecute comandos. Leer
  `.git/config` sí se puede: es útil y casi nunca lleva secretos (límite asumido).
- Claude Code y Codex: `~/.claude/hooks/`, `~/.claude/CLAUDE.md`, `~/.claude/agents/`,
  `~/.claude/commands/`, `~/.claude/plugins/`, cualquier `.claude/settings*.json` (del usuario o del
  proyecto), cualquier `.mcp.json` y `~/.codex/config.toml`.
- Otras herramientas que ejecutan lo que encuentran: `.vscode/tasks.json`, `*.pth`,
  `sitecustomize.py` y `usercustomize.py` (Python los ejecuta al arrancar) y `.yarnrc.yml`.
- La configuración del propio local-delegate: los `*.json` del directorio de datos (`daemon.json`,
  `backend-params.json`, `language.json`…) y el YAML de `LLAMASWAP_CONFIG`.

`LOCAL_DELEGATE_DENY_PATHS` se lee **al arrancar** el servidor o el daemon: cambiarla exige
reiniciarlo, y una ruta relativa se resuelve contra el directorio de trabajo del daemon, así que
conviene ponerlas absolutas. En el error sale como «lista del usuario».

Límites conocidos:

- Un enlace duro (*hard link*) a un fichero protegido tiene su propio nombre y ruta y no se
  reconoce.
- Entre la comprobación y la lectura o escritura hay una ventana: si otro proceso cambia un enlace
  simbólico o una *junction* justo en ese momento, la comprobación no lo ve.

Si necesitas leer una de estas rutas, hazlo tú con los permisos de Claude Code.

## Hooks de lectura (opt-in, solo Claude Code)

Los hooks son un mecanismo **exclusivo de Claude Code**: en Claude Desktop no existen, así que
nada de esta sección le aplica. Se instalan con `install --enable-read-hook`, que registra los
dos: el de la tool `Read` y el de `Bash|PowerShell`. Van juntos a propósito — son una regla sola
sobre dos caminos, y cerrar `Read` dejando `cat informe.md` abierto no cambia la conducta, la
muda de sitio.

**Imágenes y documentos.** Desde la 0.44.1, un `Read` de una imagen por encima del umbral que
acepta `local_describe_image` (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`) recibe esa tool con
`path`, nunca `local_extract` ni una lectura por rangos de líneas, que no sirven para un binario.
El resto pasa en silencio: `.svg`, `.bmp`, `.ico`, una imagen por debajo del umbral y los
documentos `.pdf`/`.ipynb`, que `Read` tampoco muestra por líneas. El mod de lectura del plugin
sigue la misma regla.

| Variable | Default | Descripción |
|---|---|---|
| `LD_HOOK_READ_ENABLED` | `0` | Enciende el hook de lectura. `install --enable-read-hook` lo pasa como argumento, así que no hace falta ponerla a mano |
| `LD_HOOK_READ_SUGGEST_KB` | `8` | A partir de aquí se avisa. Bajó de 32 a 8 tras medir: 24 de 24 lecturas calladas por tamaño eran documentación |
| `LD_HOOK_READ_STRONG_KB` | `100` | A partir de aquí el aviso es «recomendación fuerte» |
| `LD_HOOK_READ_BLOCK` | `0` | **Rechaza** la lectura en vez de sugerir. Ver abajo |
| `LD_HOOK_ENABLED` | `1` | Interruptor del experimento: `0` apaga hooks **y** telemetría, para la rama baseline de un A/B. Solo puede apagar |
| `LD_HOOK_TELEMETRY_LOG` | *(vacío = sin telemetría)* | Fichero JSONL donde los hooks registran lo que deciden |
| `LD_HOOK_SUBAGENT_NUDGE` | `1` | Hook `PreToolUse` sobre `Agent` (REQ-099): añade al `prompt` del subagente un paso concreto para cargar y usar las `local_*`. `0` lo apaga. No hace nada si la versión instalada de Claude Code no admite `updatedInput` |

### El bloqueo

Con `LD_HOOK_READ_BLOCK=1`, una lectura **completa** de un `.md` o un `.txt` por encima del
umbral se rechaza con un mensaje que nombra la tool que sirve, el `path` para llamarla y la salida
de emergencia: leer por franjas con `offset`/`limit`, que nunca se bloquean. Lo mismo con los
volcados de shell (`cat`, `more`, `Get-Content` y, en PowerShell, `type` y `gc`) sobre una única
ruta; con una tubería, una redirección, comandos encadenados, un flag o `head` (diez líneas), no se
bloquea. Qué lee cada comando lo decide un solo clasificador (`read_classifier.py`), el mismo que
usa el mod de lectura del plugin; cada evento de telemetría lleva su `via` y su `scope` y, si su
entrada trae `transcript_path`, `project` y `project_kind` (ver
[el proyecto de cada fila](#proyecto-de-cada-fila-project-salt-project-namesjson-y-self-projectsjson)).

Nace apagado. Estas son las formas de que no bloquee:

- **Apagarlo al momento: crea el fichero `~/.claude/local-delegate-block-off`** (vacío
  vale; el nombre viejo se retiró en la 0.38.0 y ya no apaga nada). Gana a la variable
  y el hook lo mira en cada lectura, así que no hace falta cerrar ni reiniciar nada; bórralo para
  volver a encenderlo. En PowerShell:
  `New-Item "$HOME\.claude\local-delegate-block-off" -ItemType File`. Con
  `LD_HOOK_READ_SWITCH_FILE` se puede poner en otra ruta.
- `LD_HOOK_READ_BLOCK=0`. Ojo: una sesión ya abierta sigue con el valor con el que arrancó,
  porque hereda el entorno del lanzador. Por eso existe el fichero.
- Que el backend local no responda. El hook lo sondea él mismo (300 ms, cacheado un minuto) en vez
  de fiarse de las delegaciones anteriores, que sería un círculo cerrado: sin delegaciones no hay
  marca fresca, sin marca fresca no se bloquea, y sin bloqueo no hay delegaciones.
- Que el modelo que haría el resumen esté **en enfriamiento**: el hook lee el mismo
  `cooldown.json` que el servidor (o `enfriamiento.json`, que escribía un daemon anterior a la
  0.38.0, si no hay `cooldown.json`) y, si ese modelo está parado, deja pasar la lectura. Mira el
  modelo por defecto del rol, o `LOCAL_DELEGATE_MODEL_LONG`/`_MECHANICAL` si el cliente las tiene.
- `LD_HOOK_ENABLED=0`.

Cada evento de la telemetría lleva `block` (`on`, `off_file` u `off_variable`), para que una
medición sepa en qué estado estaba la regla. Hasta la versión anterior la clave se llamaba `bloqueo`
(`encendido`, `apagado_fichero`, `apagado_variable`), y el motivo de cada decisión, `motivo` (hoy
`reason`); el panel y los scripts de medición leen los dos formatos, también mezclados en el mismo
fichero. Antes de la 0.38.0, si un hook leía un nombre viejo (una variable o el interruptor), su
evento lo decía en `deprecated_names`; desde la 0.38.0 los hooks solo leen los nombres nuevos, y
`doctor` sigue avisando de esos eventos mientras queden en los últimos 7 días del fichero.

**Las lecturas por otros MCP se cuentan, no se bloquean.** `--enable-read-hook` registra el mismo
hook para las tools de lectura de otros servidores MCP (`mcp__*__read_*` y
`mcp__*__get_file_contents`). Por ese camino solo deja un evento con `route: mcp`: sin contarlas,
una subida de las delegaciones no distinguiría «se delegó» de «se leyó por otro sitio».

`.json`, `.csv`, `.log` y `.yaml` **se avisan pero no se bloquean**: ahí se busca un valor exacto
—un `package.json`, la línea del error— y un resumen no sustituye a la lectura. El código no dice
nada, ni antes ni ahora.

## Nombres retirados en la 0.38.0

Cuatro variables cambiaron de nombre al pasar a inglés en la 0.35.0. El nombre viejo funcionó con
aviso desde la 0.35.0 y **en la 0.38.0 se retiró**: ya no tiene efecto.
La tabla queda como referencia de qué renombrar **a mano**. Hasta la 0.40.x, `doctor` (check
«nombres obsoletos») y `local_status` avisaban del nombre viejo; **desde la 0.41.0 ya no avisan**
ni `update` lo migra: si lo tienes puesto, no hace nada y nadie te lo dice. Búscalo tú en la shell,
en el bloque `env` de `~/.claude/settings.json` y en el lanzador del daemon.

| Nombre nuevo | Nombre viejo |
|---|---|
| `LD_HOOK_READ_BLOCK` | `LD_HOOK_READ_BLOQUEAR` |
| `LD_HOOK_READ_SWITCH_FILE` | `LD_HOOK_READ_INTERRUPTOR` |
| `LOCAL_DELEGATE_STRUCTURED_SUMMARY` | `LOCAL_DELEGATE_RESUMEN_ESTRUCTURADO` |
| `LOCAL_DELEGATE_COST_FALLBACK` | `LOCAL_DELEGATE_COSTE_RESPALDO` |

Lo mismo pasó con el subcomando `recompute-cost` (antes `recalcular-coste`) y su opción
`--reset-calibration` (antes `--reiniciar-calibracion`): hasta la 0.40.x los nombres viejos daban
un error que nombraba el nuevo; desde la 0.41.0 son un subcomando o una opción desconocidos más, y
el error de argumento (código 2) es el genérico, con la lista de subcomandos válidos.

Y con el fichero que apaga el bloqueo: `~/.claude/local-delegate-block-off` (antes
`local-delegate-bloqueo-apagado`). El viejo ya no apaga nada y, desde la 0.41.0, `doctor` tampoco
avisa si existe: bórralo y crea el nuevo.

Entre la 0.38.0 y la 0.40.x, `local-delegate update` (y también `install`) migraba lo que podía:
renombraba las claves viejas del `env` de `~/.claude/settings.json` y el fichero interruptor viejo,
con una copia previa en `settings.json.retired-names.bak` (con el `env` completo, que puede contener
claves: bórrala cuando compruebes que todo va bien). Desde la 0.41.0 ya no migra nada: quien salte
desde una 0.37 o anterior renombra a mano.

### Nombres en disco que cambiaron

Los hooks y el daemon comparten ficheros en el temporal del usuario. Desde esta versión se escriben
con el nombre nuevo, y el daemon sigue leyendo el viejo, por si queda instalado un hook de una
versión anterior:

| Nombre nuevo | Nombre viejo | Qué es |
|---|---|---|
| `local-delegate-blocks.jsonl` | `local-delegate-bloqueos.jsonl` | notas de cada bloqueo, para cruzarlo con la delegación |
| `local-delegate-calls/` | `local-delegate-llamadas/` | notas del hook de atribución |
| `local-delegate-health-<huella>.json` | `local-delegate-salud-<huella>.json` | caché de un minuto de «el backend responde» |
| hook `record_call.py` | hook `anotar_llamada.py` | `install`/`update` retiran el viejo (copia y registro) |

## Auto-arranque de llama-swap (opt-in)

Solo se usa si `LOCAL_DELEGATE_AUTOSTART=1`. Específico de llama-swap.

| Variable | Default | Descripción |
|---|---|---|
| `LOCAL_DELEGATE_AUTOSTART` | `0` | `1` intenta arrancar llama-swap si el endpoint no responde |
| `LLAMASWAP_EXE` | *(busca `llama-swap` en las carpetas absolutas del PATH)* | Ruta **absoluta** al ejecutable. Desde la 0.44.0, si no es absoluta o el fichero no existe, avisa y no arranca (no cae al `PATH`); y nunca se ejecuta un `llama-swap` de la carpeta actual |
| `LLAMASWAP_CONFIG` | *(vacío)* | Ruta al `config.yaml` de llama-swap. Fuera del auto-arranque también la usan el turno y la afinidad (ver [arriba](#turno-afinidad-y-lentitud)) y `llamaswap residency` |
| `LLAMASWAP_LISTEN` | `127.0.0.1:9292` | host:puerto de llama-swap. Fuera de loopback, cualquiera de la red usa el backend sin pasar por el token del daemon: `doctor`, `local_status` y el arranque lo avisan si llama-swap no pide clave |
| `LLAMASWAP_WATCH_CONFIG` | `0` | `1` añade `-watch-config` cuando hay `LLAMASWAP_CONFIG` |
