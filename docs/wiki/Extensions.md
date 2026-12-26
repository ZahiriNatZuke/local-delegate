**Español** · [English](Extensions.en.md)

# Extensiones

Una extensión es un paquete de Python instalado en el mismo entorno que `local-delegate` y que le
añade comportamiento al daemon, al servidor MCP y a la CLI. Sin extensiones, todo funciona como
siempre.

Las extensiones se ejecutan **dentro del proceso** y ven los eventos de cada llamada: instala solo las
de confianza.

## El entry point

El paquete declara un entry point en el grupo `local_delegate.extensions`. Su nombre es el de la
extensión y su valor, una función `register(registry)`:

```toml
[project.entry-points."local_delegate.extensions"]
example = "example_extension:register"
```

Se instala en el entorno de la herramienta, y `local-delegate update` la conserva:

```bash
uv tool install "local-delegate-mcp[llamaswap]" --with ./example-extension
```

Cada proceso busca y registra las extensiones una sola vez: después de instalar una, reinicia el
daemon y el cliente. `local-delegate doctor` y `local_status` dicen cuáles hay y si cargaron.

Ese nombre también dice dónde guarda la extensión su estado: en la carpeta `<nombre>/` y en el
fichero `<nombre>.toml` de la carpeta de datos de local-delegate. Mientras haga falta la puerta de
política, el asistente no puede cambiarlos ni borrarlos ([Seguridad](Security.md)); lo que la
extensión guarde en otro sitio no tiene esa protección.

## `register` y los métodos de `Registry`

Un ejemplo completo, con un método de cada clase. `register` solo puede añadir cosas mientras se
ejecuta: hacerlo después da error. Todo es síncrono. Los procesos de los hooks también importan el
módulo, así que conviene dejar los imports pesados dentro de las funciones.

```python
import sys
from fnmatch import fnmatch

from local_delegate.extensions import USER, Denied, Identity, PolicyDecision


def authenticate(token):
    """Identidad de un token Bearer, o None si no es de esta extensión."""
    if token == "example-token":  # en una extensión real: compara con tu almacén, en tiempo constante
        return Identity(user="ana", kind=USER)
    return None


def guard(intent):
    """Antes de ejecutar una tool. intent: tool, path, user, backend, policy y, a veces, target."""
    if intent["tool"] == "local_translate" and intent["backend"] == "remote":
        raise Denied("las traducciones no salen de esta máquina")


def sink(event):
    """Después de cada llamada. event["event"] es "usage", "call" o "policy"."""
    if event["event"] == "policy":
        # A stderr: la salida estándar es del protocolo MCP y de los hooks.
        print(f"política: {event['action']} {event['path']}", file=sys.stderr)


def policy(path, policy_file):
    """Qué dice ese fichero de política sobre path: una PolicyDecision, o None si no opina."""
    import tomllib

    rules = tomllib.loads(policy_file.read_text(encoding="utf-8-sig"))
    mode = rules.get("mode", "enforce")
    for pattern in rules.get("block", []):
        if fnmatch(path.name, pattern):
            return PolicyDecision("block", mode, rule=pattern)
    return None


def configure(parser):
    parser.add_argument("name", nargs="?", default="mundo")


def run(args):
    print(f"hola, {args.name}")
    return 0


def register(registry):
    from fastapi import APIRouter, Request

    from local_delegate.extensions import request_identity

    router = APIRouter()

    @router.get("/api/example/whoami")
    def whoami(request: Request):
        identity = request_identity(request.scope)
        return {"user": identity.user if identity else None}

    registry.add_authenticator(authenticate)
    registry.add_call_guard(guard)
    registry.add_event_sink(sink)
    registry.add_policy_provider(policy)
    registry.add_web_router(router, kinds=("user",))
    registry.add_cli("example", configure, run)
```

| Método | Qué hace |
|---|---|
| `add_authenticator(fn)` | `fn(token)` reconoce un token `Bearer` del puerto. Gana la primera respuesta. La `Identity` es de tipo `admin`, `user` o `machine` y lleva un usuario, que queda en la fila de uso. No crea sesión de navegador |
| `add_call_guard(fn)` | `fn(intent)` antes de cada tool. Una excepción detiene la llamada; el mensaje de `Denied` se le enseña a quien llamó |
| `add_event_sink(fn)` | `fn(event)` después. `Denied` retiene la respuesta; cualquier otro error se cuenta y no detiene nada |
| `add_policy_provider(fn)` | `fn(path, policy_file)` evalúa un fichero de política (abajo) |
| `add_web_router(router, kinds=…)` | Un `APIRouter` de FastAPI en el daemon, para los tipos de identidad indicados (`admin` entra siempre). Una ruta del núcleo sigue siendo del núcleo. No se sirven su `lifespan` ni sus WebSocket |
| `add_cli(name, configure, run)` | El subcomando `local-delegate <name>`: `configure(parser)` y `run(args)`, que devuelve el código de salida. El nombre va en minúsculas, dígitos y guiones (hasta 40), no puede ser `hook`, y si el núcleo ya lo usa, gana el núcleo |

Una identidad que no es `admin` solo llega a las rutas registradas para su tipo.

## Fallo cerrado

Una extensión instalada que no funciona no equivale a «no hay extensión»:

| Fallo | Qué pasa |
|---|---|
| El import o `register` fallan, o registra algo no válido | Se descarta todo lo que había registrado, el puerto exige credencial (aunque no haya `LOCAL_DELEGATE_WEB_TOKEN`), los ficheros de política bloquean y `doctor` da error |
| Un autenticador lanza una excepción o devuelve algo que no es una identidad con usuario | La petición se rechaza y no se pregunta al siguiente |
| Una guarda lanza cualquier excepción | La llamada no se ejecuta |
| Un receptor de eventos lanza `Denied` | No se entrega la respuesta |
| Un receptor de eventos lanza otra excepción | Se cuenta (`doctor`, `local_status`) y la llamada sigue |
| Un evaluador de políticas lanza una excepción | `block` en `enforce` |

## El fichero de política, visto por el núcleo

`.local-delegate-policy.toml` rige su carpeta y las de debajo. Se miran todos los que haya por encima
de una ruta, tanto de la ruta escrita como de la real (con los enlaces resueltos), y gana la respuesta
más estricta: primero `enforce` sobre `report` y después `block` sobre `local_only` sobre `allow`.

El núcleo exige que sea un fichero normal, TOML válido en UTF-8 y de 1 MiB como mucho; si no, bloquea.
El formato de las reglas lo decide la extensión. La única clave que lee el núcleo es `mode`, para
proteger el propio fichero: solo si todos los que lo rigen dicen `mode = "report"` puede un cliente
cambiarlo desde la puerta de política. Las tools de local-delegate no lo escriben nunca.

Con el evaluador de arriba, este fichero bloquea los `.secret.md`:

```toml
mode = "enforce"
block = ["*.secret.md"]
```

Sin ningún evaluador instalado el fichero no bloquea nada, salvo que la máquina tenga la marca de
política obligatoria (un fichero `policy-required` en la carpeta de datos), y entonces se deniega.
`local_only` además exige que el backend esté declarado como propio
([Configuración](Configuration.md)). La puerta de los clientes y sus límites están en
[Seguridad](Security.md).
