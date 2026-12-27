**Español** · [English](Cloud-or-local.en.md)

# Local, API o GPU alquilada

`local-delegate` manda el trabajo mecánico (resumir, extraer, revisar lint, traducir) a un modelo.
Ese modelo puede estar en tu propia máquina, en una API de pago o en una GPU alquilada que tú
mismo levantas. Esta página ayuda a elegir, dice qué sale de la máquina en cada caso, cómo se
guarda la clave y cómo ver el gasto, y explica cómo se midió que las tools de texto son fiables.

## Índice

- [Cuándo conviene cada opción](#cuándo-conviene-cada-opción)
- [Qué sale de la máquina](#qué-sale-de-la-máquina)
- [Local](#local)
- [API de pago: OpenRouter, Scaleway o custom](#api-de-pago-openrouter-scaleway-o-custom)
- [GPU alquilada: `setup --serve` y `setup --join`](#gpu-alquilada-setup---serve-y-setup---join)
- [La clave queda atada a su host](#la-clave-queda-atada-a-su-host)
- [Costes y cómo verlos en el panel](#costes-y-cómo-verlos-en-el-panel)
- [Método de la batería de fidelidad](#método-de-la-batería-de-fidelidad)

## Cuándo conviene cada opción

| Opción | Conviene si | No conviene si |
|---|---|---|
| **Local** (`setup --local` o un backend propio en tu PC) | El contenido es sensible, tu GPU tiene VRAM suficiente y quieres coste cero por llamada. | No tienes GPU capaz o quieres que el trabajo no dependa de tu máquina encendida. |
| **API de pago** (`install --provider openrouter`, `scaleway` o `custom`) | No tienes GPU, el volumen es bajo o quieres un modelo que tu hardware no mueve. | El contenido no puede salir de tu control, o el volumen es alto y pagas por token sin mirarlo. |
| **GPU alquilada** (`setup --serve` en un servidor tuyo, `setup --join` desde tu PC) | Quieres un modelo grande en tu nombre, con tus claves y tu servidor, sin depender de un proveedor de API. | No quieres administrar un servidor, ni pagar por horas aunque no lo uses. |

Regla práctica: empieza en local. Si tu hardware no da abasto, pasa a una GPU alquilada que
controlas tú. Usa una API de pago solo cuando te compense el precio por llamada y aceptes que el
contenido sale hacia un tercero.

## Qué sale de la máquina

| Caso | Qué sale | A dónde |
|---|---|---|
| Local | Nada. El texto y los ficheros se leen y se procesan en tu PC. | Ninguno fuera de tu máquina. |
| API de pago | El prompt, el texto del fichero que pasaste con `path` y la respuesta. | Al proveedor que elegiste (OpenRouter o Scaleway), con su política de retención. |
| GPU alquilada | Lo mismo que con API, pero hacia un servidor que tú administras, por `https`. | Tu servidor. Quien lo alquila puede ver el tráfico si no lo cifras de extremo a extremo. |

Antes de escribir la configuración de una API de pago, `install --provider` avisa de la privacidad.
Con OpenRouter puedes limitar las llamadas a proveedores que no retienen datos (modo
`zero_retention` en `providers.py`). Esa elección es tuya; la herramienta no la decide por ti.

## Local

Camino todo local, con descarga fijada y verificada de llama.cpp, llama-swap y los modelos:

```bash
local-delegate setup --detect          # solo lectura: GPU, VRAM, RAM y perfil propuesto
local-delegate setup --local --dry-run # muestra los pasos sin ejecutarlos
local-delegate setup --local --tier 16 # perfil por VRAM en GB (8, 12, 16, 24 o 48)
```

`setup --detect` no cambia nada; `--dry-run` tampoco. Si ya tienes un backend local, basta con
`install` (ver [Instalación de la integración](Integration-install.md)).

**Limitación conocida de los perfiles de 8 y 12 GB.** En esos perfiles el modelo pequeño del perfil
sirve los roles `long` y `code` mediante alias de llama-swap que usan los nombres por defecto. Por
eso el log y el panel muestran `qwen38-27b` e `inkling2-mini` aunque quien responda sea `gemma3-4b`
o `gemma4-12b`. Además, `local_describe_image` no está disponible en esos perfiles.

## API de pago: OpenRouter, Scaleway o custom

```bash
local-delegate install --provider openrouter --api-key-env
local-delegate install --provider scaleway --api-key-env
local-delegate install --provider custom --base-url https://api.ejemplo.com/v1 --api-key-env
```

- `--provider` pone la URL, un modelo por rol (`--model-mechanical`, `--model-long`, `--model-code`,
  `--model-vision`) y guarda la clave en el almacén del sistema.
- `--api-key-env` reenvía `LOCAL_DELEGATE_API_KEY` desde el entorno. **Nunca escribe el secreto**
  en la configuración ni en la línea de comandos. Pásalo por variable de entorno.
- `custom` solo acepta `https://` hacia otra máquina; `http://` queda permitido solo en loopback.
- Un proveedor de API no se marca como «API de pago» salvo que lo declares. Con `custom` el tipo
  es «sin tipo» hasta que pases `--backend-kind other`.

Para ver qué modelos y roles usa cada perfil, consulta [Catálogo de tools](Tools.md#qué-modelo-usa-cada-perfil).

## GPU alquilada: `setup --serve` y `setup --join`

El flujo completo, con sus opciones y ejemplos, está en
[Backend remoto Mac → PC](Remote-backend.md#servir-y-unirse-con-el-asistente-setup---serve-y-setup---join).
Resumen de lo que hace cada parte:

- `setup --serve` deja tu servidor sirviendo el backend a otras máquinas. Genera `serve.sh` (Docker,
  systemd y una clave en fichero con permisos `0600`) y `cloud-init.yaml`. Con `--dry-run` no escribe
  nada. El acceso va por Tailscale (por defecto, solo dentro de tu tailnet) o por Caddy con
  `--tls caddy --domain <tu-dominio>`.
- `setup --join <URL>` comprueba la clave por `https`, la guarda en el almacén del sistema y ejecuta
  `install --base-url` con `--backend-kind llama-swap`. Un servidor propio, también en un dominio
  público, no se confunde con una API de pago.
- Si Caddy ya tiene un `Caddyfile` en el servidor, `setup --serve` no lo pisa: escribe su sitio en
  `/etc/caddy/local-delegate.caddy` y lo importa. Si `caddy validate` falla, repone el original.

## La clave queda atada a su host

Cada clave del backend se guarda en el almacén del sistema con el nombre
`local-delegate-remote@<esquema://host:puerto>`. Solo se envía al host al que pertenece.

- Si cambias de proveedor o de servidor, `install --provider` o `setup --join` piden **otra** clave.
  No reutilizan la de otro host.
- La clave de un host distinto nunca sale hacia el host equivocado. Si `BASE_URL` apunta a otro
  host, el programa avisa y no la envía.
- Las entradas antiguas, sin host, se atan al `BASE_URL` que usa el MCP la primera vez, con un aviso
  en stderr. No se borran: otras piezas del programa todavía las leen.
- Si rotas la clave a mano, usa el almacén del sistema de tu sistema operativo; no la pegues en el
  `.env` ni en un comando.

Esto se comprueba con `tests/test_backend_key_host.py` (dos servidores en loopback, cambio de
proveedor, clave atada, rotación y retiro).

## Costes y cómo verlos en el panel

- **Gasto real del backend de pago**: el panel tiene una sección «Gasto del backend». Cuando el
  proveedor informa el coste en la respuesta (`usage.cost`, OpenRouter), esa cifra manda siempre.
  La sección explica cómo se calcula en su diálogo de información.
- **Equivalente a precio de la API de Claude**: la tarjeta de ahorro del panel mide lo que te habría costado a
  precio de API lo que Claude no leyó. Es una estimación y se calcula con `cloud-prices.json`. No es
  lo que pagas al proveedor, y el panel lo separa del gasto real.
- **Modelo local**: el gasto del backend es cero. La tarjeta de tokens cuenta lo que consumió el
  modelo local, no lo que consumió Claude.
- Los precios cambian. Antes de comparar dos opciones, mira la tarifa actual del proveedor y los
  datos de `cloud-prices.json`; no tomes una cifra fija de esta página.

Para leer las cifras de ahorro y de cuota, ver [Savings & metrics](Savings-and-metrics.md).

## Método de la batería de fidelidad

Las tools de texto (`local_summarize`, `local_extract`, `local_lint_summary`) pueden fallar en
silencio: devolver un campo con el valor de otro, un término que nunca estuvo en la fuente, una
cifra mal contada, un presupuesto de palabras incumplido o una ambigüedad sin aviso. Por eso hay
una batería que mide esos fallos con números, en vez de confiar en una lectura a ojo.

**Dónde está.** `scripts/fidelity_suite.py`. Cada caso vive en `tests/fixtures/fidelity/<id>/` con:

- una entrada sintética (el fichero o el texto de prueba),
- un `case.json` con la tool, los argumentos y las comprobaciones,
- `recorded_bad.txt`: la respuesta que dio el fallo tal como se reportó (la línea base),
- `recorded_good.txt`: una respuesta correcta, que sirve de control positivo para los tests.

**Qué mide.** Un contador por tool y por clase de fallo silencioso:

| Clase | Qué significa |
|---|---|
| `crossed_fields` | Un campo recibe el valor de otro, un marcador («N/A») o datos de una fuente vacía. |
| `invented_terms` | Términos que solo venían del `focus` aparecen como hechos en el resumen. |
| `invented_figures` | Cifras que el programa puede calcular salen mal en la respuesta. |
| `budget_exceeded` | No se respeta `max_words`, se filtra el mensaje de queja del modelo o hay secciones degradadas. |
| `silent_ambiguity` | Se elige un candidato entre varios sin avisar. |

**Cómo se corre.**

- `--offline` (por defecto): puntúa las respuestas grabadas, sin backend. Da la línea base. Cada caso
  falla por construcción, porque la respuesta grabada es la mala; no es una tasa de fallo.
- `--live`: llama al daemon en marcha para cada caso y puntúa las salidas reales. La corrida va
  dentro de una `test-window`, para que el panel aparte esas llamadas. Hazla con la máquina tranquila.

```bash
uv run python scripts/fidelity_suite.py --offline --out <evidencia>/fidelity-before.json
uv run python scripts/fidelity_suite.py --live --out <evidencia>/fidelity-after.json
```

**Resultado del último corte.** La línea base offline falla los 7 casos, como se esperaba. La
corrida en vivo puntúa 8 casos y falla 1: `local_extract`, clase `crossed_fields`. Los casos de
`local_summarize` y `local_lint_summary` pasan en vivo.

**Qué no prueba.** La batería no mide la calidad del texto del modelo, solo los fallos verificables
contra la fuente. Un caso que pasa no garantiza que el resumen sea bueno; significa que no mintió en
los puntos que se pueden comprobar.

## Ver también

- [Backend remoto Mac → PC](Remote-backend.md) — `setup --serve` y `setup --join` con ejemplos.
- [Instalación de la integración](Integration-install.md) — `install`, `--provider` y `--backend-kind`.
- [Catálogo de tools](Tools.md) — firma de cada tool y modelo que usa.
- [Configuration](Configuration.md) — variables como `LOCAL_DELEGATE_BASE_URL` y `LOCAL_DELEGATE_API_KEY`.
- [Savings & metrics](Savings-and-metrics.md) — ahorro, gasto y cuota en el panel.
