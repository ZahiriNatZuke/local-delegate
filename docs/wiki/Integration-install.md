**Español** · [English](Integration-install.en.md)

# Instalación de la integración (`install` / `uninstall`)

Instalar el MCP nunca fue solo registrar el servidor: las tools se usan de verdad cuando el
cliente además tiene los **hooks**, la **skill** y la **regla en memoria**. `local-delegate
install` deja las cuatro piezas puestas de una vez, de forma idempotente y reversible.

```bash
uv tool install local-delegate-mcp   # deja `local-delegate` en el PATH (recomendado)
local-delegate install --dry-run     # muestra cada cambio, sin escribir
local-delegate install               # aplica
local-delegate uninstall             # revierte solo lo que instaló
```

> **Sobre `uvx`.** `uvx local-delegate-mcp install` funciona y deja el andamiaje idéntico, pero
> **no instala el comando**: `uvx` monta un entorno efímero para esa ejecución y lo borra al
> terminar. El resultado desconcierta —todo queda configurado y `local-delegate doctor` responde
> «command not found»—, así que desde la 0.15.0 el `install` lo avisa al terminar y el `doctor` lo
> reporta como `[FALT]` con el comando que lo arregla.

## `setup`: el recorrido con preguntas

`local-delegate setup`, sin opciones y en una terminal, detecta lo que hay y pregunta cuatro cosas como
mucho:

1. qué clientes configurar (Claude Code, Codex, opencode y el chat de Claude Desktop);
2. dónde corren los modelos: el backend que ya tengas, descargar en esta PC lo recomendado para tu
   tarjeta (son varios gigas), un proveedor o la dirección de otra máquina tuya;
3. si arrancar el servicio al iniciar sesión, cuando no está puesto ya;
4. el resumen de todo lo que va a hacer, y sí o no.

Con otra máquina o un proveedor no se pregunta por el servicio, y la cuarta es la clave.

Hasta ese último sí no escribe nada. Después aplica los pasos y termina con los avisos de `doctor`. Sin
terminal hace lo de siempre: enseña lo detectado y acaba. `install` y las demás opciones de `setup`
siguen igual.

Para otro programa, `setup --engine <verbo>` hace lo mismo en JSON, con un objeto por línea en la salida:

| Verbo | Entrada | Salida |
|---|---|---|
| `detect` | nada | lo que hay en la máquina y unas elecciones propuestas (`suggested`) |
| `plan` | las elecciones | los pasos exactos, con lo que se escribe, y una huella de aquello de lo que parten |
| `apply` | el plan, tal cual | un aviso por paso (`started`, `done`, `failed`, `skipped`) y `finished` |
| `verify` | nada | el diagnóstico de `doctor` |

`apply` se niega, con el código 3 y sin escribir nada, si algo cambió desde que se hizo el plan. La
clave de un proveedor nunca va en esos datos: se dice el **nombre** de la variable que la tiene
(`key_env`).

## Qué instala

| Componente | Destino | Notas |
|---|---|---|
| Entrada MCP | Claude Code (`claude mcp add-json --scope user`, o `~/.claude.json` si no está la CLI), `~/.codex/config.toml` y opencode (`opencode mcp add`, o `~/.config/opencode/opencode.json[c]` si no está la CLI) | `stdio` con `uvx` por defecto; `--mcp-mode http` apunta al daemon compartido |
| Hooks | `~/.claude/hooks/local-delegate/` + registro en `~/.claude/settings.json` | `UserPromptSubmit`, `SubagentStart` (recordatorio de cargar las tools `local_*` en cada subagente, salvo en uno cuya lista cerrada de `tools:` no las trae, #664) y `record_call.py` (`PreToolUse` sobre `mcp__local-delegate__.*`) siempre; los de lectura (`PreToolUse`/`Read` y `PreToolUse`/`Bash\|PowerShell`) solo con `--enable-read-hook`, que los deja activos. `record_call.py` (antes `anotar_llamada.py`) no avisa ni bloquea: anota qué agente pidió cada delegación, con qué esfuerzo y en qué transcript, para que el log de uso guarde su modelo (ver [Savings & metrics](Savings-and-metrics.md#coste-equivalente-a-precio-de-api)) |
| Hooks de Codex | `~/.codex/hooks.json`, junto a los hooks que ya tengas | dos hooks consultivos: `UserPromptSubmit` (el mismo aviso de tarea mecánica que en Claude Code) y `SubagentStart` (cómo usar las `local_*` con `path` en cada subagente); `codex-tool-guard` (`PreToolUse` sobre Bash, `apply_patch` y lecturas MCP), que resume las lecturas grandes de prosa y frena la escritura sobre lo leído solo resumido; y `codex-mcp-call` (`PreToolUse` sobre las tools de `local-delegate`), que solo anota quién pidió cada delegación. Con Codex instalado (o `--clients codex`) y una instalación por `uv tool`; Codex no los ejecuta hasta que los apruebas en `/hooks` (ver [Hooks de Codex](#hooks-de-codex)) |
| Skill | `~/.claude/skills/local-delegation/SKILL.md` y `~/.config/opencode/skill/local-delegation/SKILL.md` | regla de oro + catálogo de tools |
| Memoria | bloque entre marcadores en `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md` y `~/.config/opencode/AGENTS.md` | resumen corto de la regla, siempre cargado |
| Idioma | `language.json` en el directorio de datos | el idioma de la sesión en que corre `install` (o `update`), para el daemon y los hooks, que no ven tu shell. La skill, el bloque y el catálogo de los subagentes se escriben en ese idioma. Ver [Idioma](Language.md) |
| Autocompletado del shell (opt-in) | fichero de completado y `installed.json` en `<datos>/completion/`, más un bloque entre marcadores en el perfil de PowerShell, zsh o bash | solo con `--shell-completion`; ver [Autocompletado del shell](#autocompletado-del-shell) |

## A quién configura

Por defecto (`--clients auto`), **solo los clientes que están instalados**: se mira si existen
`~/.claude`, `~/.codex` y el directorio de configuración de opencode. En una máquina con un solo
cliente ya no se crea el directorio del otro, que era lo que pasaba con el antiguo default
`--target all`.

```bash
local-delegate install                      # los que estén instalados
local-delegate install --clients codex      # ese, exista o no (orden explícita)
local-delegate install --clients opencode   # idem
local-delegate install --target all         # los tres, como antes
```

> **Dónde está la configuración de opencode.** En `~/.config/opencode/`, **no** en `~/.opencode/`,
> y `XDG_CONFIG_HOME` gana sobre el HOME si está puesta — medido contra opencode 1.18.11 con
> `opencode debug paths`. El paquete deriva esa ruta en un solo sitio
> (`install.opencode_dir`), así que `install` y `doctor` miran siempre el mismo fichero.
> Con `--home` la variable se ignora, para que el árbol simulado siga siendo un sandbox.

Si no hay ninguno, no se escribe nada, se dice qué se buscó y el comando termina bien (exit 0).

## Garantías

- **Idempotente.** Los bloques de Markdown/TOML van entre marcadores `local-delegate:begin/end`
  y se reemplazan, nunca se duplican; los hooks se desregistran antes de volver a registrarse.
- **No pisa nada ajeno.** Los hooks de terceros, el resto de `settings.json`, el resto de tu
  `CLAUDE.md` y las otras entradas de `config.toml` se conservan intactos.
- **Pregunta antes de reemplazar tu entrada MCP de Codex.** Si en `~/.codex/config.toml` hay una
  sección `[mcp_servers.local-delegate]` que escribiste tú (sin marcadores), `install` pide
  confirmación. Sin terminal para preguntar —CI, salida redirigida— la conserva y sigue con el
  resto; `--force-mcp-codex` la reemplaza sin preguntar. Al **desinstalar** sí se quita sin
  preguntar: ahí retirarla es justo lo que pediste.
- **`--home` es de verdad un sandbox.** Con un HOME simulado no se invoca el binario `claude`,
  porque `claude mcp add-json --scope user` escribe siempre en tu `~/.claude.json` real, ignore
  lo que ignore el `--home`.
- **Backups.** Cada archivo compartido que se edita deja un `.bak` al lado, **una sola vez**: la
  primera que local-delegate lo toca. Después no se pisa (ni uno `.bak` que ya fuera tuyo), así que
  guarda el estado de antes de la integración. Si el resultado es idéntico al fichero, no se
  reescribe ni se crea `.bak`.
- **Escrituras atómicas (desde la 0.44.0).** `~/.claude.json`, `~/.claude/settings.json` y el resto
  se escriben en un temporal de la misma carpeta y se reemplazan de golpe, conservando BOM, fin de
  línea y permisos: un corte a mitad no deja el fichero truncado. Justo antes de reemplazar se relee:
  si Claude Code lo guardó entretanto, el cambio se reaplica sobre lo nuevo; si vuelve a cambiar, o
  en Windows sigue bloqueado, la acción falla con un mensaje claro sin tocarlo.
- **Solo UTF-8 (desde la 0.44.0).** Un `CLAUDE.md`, `AGENTS.md`, `config.toml` de Codex o
  `~/.claude.json` que no esté en UTF-8 (cp1252, UTF-16) o no se pueda abrir no se reescribe: la
  acción falla diciendo qué fichero es y lo deja intacto. Guárdalo en UTF-8 y repite. Un UTF-8 con
  BOM sí vale. `update` cambia el pin de versión solo en la entrada de local-delegate.
- **Sin secretos.** `--api-key-env` reenvía `LOCAL_DELEGATE_API_KEY` desde el entorno
  (`${LOCAL_DELEGATE_API_KEY}` en Claude Code, `env_vars` en Codex, `{env:LOCAL_DELEGATE_API_KEY}`
  en opencode — cada uno tiene su sintaxis y la del otro **no** se expande): la key nunca se escribe.
- **Con opencode, no se pisa un fichero que lleve comentarios.** Su configuración es JSONC y
  admite comentarios aunque el fichero se llame `.json`; reescribirla con un serializador de JSON
  los borraría **sin que el fichero pareciera roto**. Por eso el camino normal es su propia CLI
  (`opencode mcp add`, que los conserva), y cuando esa CLI no está y el fichero tiene comentarios
  —o no se puede parsear— la entrada MCP **no se escribe**: se avisa con la ruta y se sigue con el
  resto de componentes. Instalar la CLI de opencode y repetir el `install` lo resuelve.
- **En opencode nunca se escribe una clave que no sea `mcp`.** Una clave de primer nivel ajena al
  esquema puede dejar el cliente sin arrancar, y **cuánto** depende de su versión: medido el
  2026-09-08 con los dos binarios a la vez, opencode `1.18.11` rechaza el config entero
  (`Unrecognized key`) y `1.18.29` ya tolera esa clave. Como la versión la eliges tú y no nosotros,
  la regla se mantiene en su forma estricta; lo que **no** ha cambiado en ninguna versión es que
  una entrada mal formada *dentro* de `mcp` —sin `type`, sin `command`, o con `command` que no sea
  un array— sí impide arrancar. Por eso ahí no hay marcadores `local-delegate:begin/end`: la
  entrada se identifica por su nombre, como en Claude Code. Consecuencia: en opencode no hay
  pregunta previa equivalente a `--force-mcp-codex`, porque no hay forma de distinguir una entrada
  nuestra de una que escribiste tú.
- **El perfil del shell, intacto fuera del bloque.** El autocompletado es opcional
  (`--shell-completion`) y reversible: `uninstall` deja el perfil byte a byte como estaba. Se
  respeta la codificación del perfil (UTF-8 con o sin BOM, UTF-16 con BOM o ANSI, como un perfil de
  Windows PowerShell 5.1 con tildes), su fin de línea y los enlaces simbólicos (se escribe en el
  destino). La copia va a `<perfil>.local-delegate.bak`, nunca al `.bak` que pueda ser tuyo. Un
  perfil que no se puede leer, con bytes NUL sin marca de UTF-16 o con un marcador sin pareja no se
  toca, y se avisa.
- **Reversible.** `uninstall` borra los directorios propios y quita solo sus entradas.

## Comprobarlo desde el propio cliente

Cada cliente sabe decir si ve el servidor, y eso comprueba el camino entero —no solo que el
fichero esté escrito—:

```bash
claude mcp list
codex mcp list
opencode mcp list      # debe decir: ✓ local-delegate connected
```

> **opencode no puede responder preguntas.** Declara la capability `roots` pero **no**
> `elicitation` (medido contra la 1.18.11), así que las tools que saben preguntar en vez de fallar
> —backend caído, modelo inexistente, `output_format` vacío— con opencode vuelven al mensaje de
> error de siempre. No es un fallo de la instalación y `doctor` lo enseña en la línea
> «clientes MCP observados».

## Opciones

| Flag | Efecto |
|---|---|
| `--dry-run` | describe los cambios sin escribir nada |
| `--clients auto \| claude \| codex \| opencode` | cliente(s) a configurar (repetible; default `auto`) |
| `--force-mcp-codex` | reemplaza sin preguntar una entrada de Codex escrita a mano |
| `--codex-direct-tools` / `--no-codex-direct-tools` | pone o quita `"deferred"` en `omit_tools_from` de la entrada de Codex: las tools de local-delegate van en la lista inicial del modelo en vez de tras `tool_search` (unos 15,8 KB más por turno). **Sin ninguno de los dos se conserva lo que tuviera la tabla.** Ver [Codex: qué tiene y qué no del mod](Codex-capabilities.md#tools-directas-en-vez-de-tool_search) |
| `--target claude \| codex \| opencode \| all` | histórico, equivale a `--clients`; `all` fuerza los tres aunque no estén instalados. No se combina con `--clients` |
| `--no-hooks` / `--no-skill` / `--no-memory` / `--no-mcp` | excluye ese componente |
| `--agents` | actualiza tus subagentes de `~/.claude/agents/` (opt-in, ver abajo) |
| `--agent NOMBRE` | con `--agents`: elige el subagente `NOMBRE` (el fichero sin `.md`): si declara `tools:` sin las `local_*`, las recibe; si ya delega, se pone al día; repetible. Solo se tocan los elegidos |
| `--enable-read-hook` | registra **y enciende** los dos hooks de lectura: `PreToolUse`/`Read` y `PreToolUse`/`Bash|PowerShell`. Van juntos porque son una regla sola sobre dos caminos —cerrar `Read` y dejar `cat informe.md` abierto solo muda la conducta de sitio—. Registra además el mismo hook para las tools de lectura de otros MCP (`mcp__*__read_*`, `mcp__*__get_file_contents`), que solo dejan el evento (`camino: mcp`) y nunca bloquean. Antes solo registraba: el script exigía además `LD_HOOK_READ_ENABLED=1` y la bandera no encendía nada. El **bloqueo** viene aparte y apagado (`LD_HOOK_READ_BLOCK`, ver Configuration) |
| `--mcp-mode stdio\|http` | proceso por sesión (`uvx`) o daemon compartido en `/mcp`. **Si tu backend exige API key, `http` suele ser la única opción que funciona**: el proceso `stdio` lo lanza el cliente y hereda *su* entorno, no el del lanzador del daemon, que es quien tiene el secreto. Lo avisa el check «credencial del backend» |
| `--base-url URL` | fija `LOCAL_DELEGATE_BASE_URL` en la entrada MCP (backend remoto) |
| `--api-key-env` | reenvía `LOCAL_DELEGATE_API_KEY` desde el entorno |
| `--web-token-env` / `--no-web-token-env` | con `--mcp-mode http`, hace que todos los clientes tomen el token del almacén, o les quita la credencial. **Sin ninguno de los dos, se conserva la que ya tuviera cada cliente**, y al que no tenga ninguna se le pone la del almacén |
| `--pin-version X.Y.Z` | fija la versión del paquete en la entrada MCP |
| `--python RUTA` | intérprete con el que corren los hooks (default `python3`, `python` en Windows) |
| `--home RUTA` | HOME alternativo (útil para probar la instalación en un sandbox) |
| `--no-client-cli` | no usar el binario `claude`; edita `~/.claude.json` directamente |
| `--shell-completion [auto \| powershell \| zsh \| bash]` | deja cargado el autocompletado de la CLI en el perfil del shell (sin valor, `auto`: los de esta máquina; repetible). En `uninstall`, quita solo el autocompletado. Ver [Autocompletado del shell](#autocompletado-del-shell) |

El intérprete por defecto **no** es el que ejecuta el instalador: bajo `uvx` ese vive en un
entorno efímero que desaparece al terminar el comando y dejaría los hooks apuntando a una ruta
inexistente.

## Mantener tus subagentes al día: `--agents`

Si tienes subagentes en `~/.claude/agents/` que delegan en local-delegate, cada tool nueva del MCP
los deja desactualizados: hay que añadirla a su `tools:` y refrescar el catálogo que traen en
prosa. `--agents` lo hace por ti.

```bash
local-delegate install --agents --dry-run                # enseña qué agentes cambiarían
local-delegate install --agents --agent revisor          # aplica a revisor.md
```

Es **opt-in a propósito**, y es el único componente que se pide en vez de excluirse: los
subagentes los escribiste tú, no son andamiaje nuestro.

Cuatro reglas gobiernan lo que toca:

1. **Solo se tocan los agentes que eliges.** Los que ya declaran nuestras tools (los que tienen
   `mcp__local-delegate__local_delegate` en su `tools:`) y están atrasados salen en la lista
   marcados «ya delega», y se ponen al día solo si los eliges; un subagente ajeno recibe las tools
   solo si lo eliges (ver «Añadir las tools a otros subagentes»). A un agente se le añaden solo
   las `local_*` que le faltan, así que `uninstall` no le quita una que ya tenía.
2. **El catálogo se deriva de la tabla de la skill**, así que dice siempre las tools que hay de
   verdad. Un test del propio paquete falla si esa tabla y el servidor MCP se separan.
3. **Fuera de los marcadores `<!-- local-delegate:catalog:begin/end -->` no se toca nada**, y si
   no se reconoce dónde va el bloque, no se inserta: no se adivina.
4. **Cada fichero modificado deja su `.bak`** la primera vez que se toca, y no se pisa después.

### Añadir las tools a otros subagentes

La evidencia de una máquina real fue 78 de 84 subagentes con `tools:` explícito y ninguno con las
`local_*`: un subagente con `tools:` no hereda las tools del MCP, así que no puede delegar. Con
`--agents`, `install` lista esos agentes y deja elegir cuáles reciben las tools:

```bash
local-delegate install --agents --dry-run              # lista los candidatos, no escribe
local-delegate install --agents --agent revisor        # añade las local_* a revisor.md
```

En una terminal, sin `--agent`, pregunta con una lista numerada (números separados por coma,
«todos» o Enter para ninguno). Sin terminal y sin `--agent` solo lista y no toca nada. Un agente sin
`tools:` hereda todas las tools y no es candidato; uno con `tools:` escrito como lista YAML de
varias líneas tampoco, porque no se reescribe lo que no se entiende. Si `~/.claude/agents/` está
dentro de un repositorio git, `install` avisa antes de empezar a escribir, también con `--agent`:
el cambio quedará como modificación sin confirmar. `uninstall` devuelve esos agentes a como estaban.

`update` hace una parte de esto sin `--agents`: si un subagente **ya** trae los marcadores de
catálogo y su bloque no es el del paquete (por ejemplo, el de la 0.34.0, que nombraba la skill
`delegacion-local`), regenera lo de entre los marcadores. No toca la línea `tools:` ni los
subagentes sin marcadores.

## Autocompletado del shell

`local-delegate completion powershell|zsh|bash` imprime por la salida estándar el script de
autocompletado de ese shell. Completa los subcomandos de todos los niveles, las opciones y los
**valores fijos** (los roles, la lista cerrada de `backend-params`, `--lang es|en`…), y deja los
valores libres —rutas, URLs— al completado normal del shell. El script es **estático**: cargarlo o
pulsar Tab no arranca Python (cada Tab cuesta 1–5 ms). Registra los dos nombres del comando,
`local-delegate` y `local-delegate-mcp`.

Lo normal es que lo deje cargado `install`. Es **opt-in**: sin la opción no se toca ningún perfil.

```bash
local-delegate install --shell-completion --dry-run       # enseña fichero, bloque y manifiesto
local-delegate install --shell-completion                 # los shells de esta máquina (auto)
local-delegate install --shell-completion bash            # uno concreto (repetible)
```

`--shell-completion` sin valor es `auto`: en Windows, PowerShell (las ediciones que haya, `pwsh` 7 y
Windows PowerShell 5.1); en macOS, zsh; en Linux, bash, y también zsh si tu `$SHELL` es zsh. Para
otro shell, nómbralo: `--shell-completion powershell --shell-completion bash` (se repite, no admite
comas). Un shell pedido que no está instalado se salta con un aviso y no cambia el código de
salida. Funciona aunque no haya ningún cliente (Claude Code, Codex u opencode) y se combina con
`--no-hooks --no-skill --no-memory --no-mcp` para instalar solo esto.

### Dónde escribe

| Pieza | Ruta |
|---|---|
| Fichero de completado | `<datos>/completion/local-delegate.ps1`, `local-delegate.bash` o `_local-delegate` (zsh), con `<datos>` el directorio de datos del producto: `%LOCALAPPDATA%\local-delegate` en Windows, `~/Library/Application Support/local-delegate` en macOS, `~/.local/share/local-delegate` en Linux, o `LOCAL_DELEGATE_LOG_DIR`. Las dos ediciones de PowerShell comparten el `.ps1` |
| Manifiesto | `<datos>/completion/installed.json`: qué shells, qué ficheros, qué perfiles tocó (y si los creó), en qué idioma y con qué versión. Lo leen `doctor`, `update` y `uninstall` |
| Perfil de PowerShell | `$PROFILE.CurrentUserAllHosts` de cada edición (`Documents\PowerShell\profile.ps1` y `Documents\WindowsPowerShell\profile.ps1`, siguiendo a OneDrive si redirige *Documents*); vale para la consola, Windows Terminal y VS Code. En macOS y Linux, `~/.config/powershell/profile.ps1` |
| Perfil de zsh | `${ZDOTDIR:-$HOME}/.zshrc` |
| Perfil de bash | `~/.bashrc`; en macOS, `~/.bash_profile` (Terminal abre shells de inicio de sesión, que no leen `.bashrc`). En Windows, el de Git Bash; el `bash.exe` de WSL no cuenta |

En el perfil va un bloque entre `# >>> local-delegate completion >>>` y
`# <<< local-delegate completion <<<` que solo carga el fichero **si existe**: borrar el fichero no
deja un perfil que dé error al abrir el shell. Con `--home` (sandbox), las rutas salen del HOME
simulado y el fichero va a `<home>/.local/share/local-delegate/completion/`.

### Alternativa sin `install`: cargarlo en cada sesión

Puedes añadir tú una de estas líneas al perfil en vez de usar `install`. Funciona igual, pero
**cada shell nuevo paga el arranque de Python** para generar el script:

| Shell | Línea | Coste al abrir el shell |
|---|---|---|
| PowerShell | `local-delegate completion powershell \| Out-String \| Invoke-Expression` | 0,8–2,1 s (medido: 0,8 s en 5.1 y 2,1 s en `pwsh`) |
| zsh | `source <(local-delegate completion zsh)` o `eval "$(local-delegate completion zsh)"` | 0,3–2 s |
| bash | `eval "$(local-delegate completion bash)"` (`source <(…)` también sirve en bash 4 o posterior; en el bash 3.2 de macOS usa `eval`) | lo que tarde Python en arrancar |

Con `install` el perfil solo hace *dot-source* de un fichero ya generado: 7–19 ms en PowerShell y
unos 2 ms en zsh. Por eso es lo recomendado.

### PowerShell: política de ejecución y 5.1

- **`RemoteSigned` basta** (y `Unrestricted` o `Bypass`): el fichero se genera en tu máquina, así
  que no necesita firma. `install` pregunta a cada edición su ruta de perfil y su política efectiva,
  y enseña las dos en una línea por edición, también con `--dry-run`.
- Con **`Restricted`, `AllSigned` o `Undefined`** (que en un Windows de escritorio equivale a
  `Restricted`), esa edición **se salta con un aviso**, sin tocar su perfil: un perfil que carga un
  script no firmado daría error cada vez que abres el shell. Para activarlo, en esa edición:

  ```powershell
  Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
  local-delegate install --shell-completion
  ```

- Si la política no se puede consultar, se escribe igualmente y se avisa.
- El script es **solo ASCII** (las tildes de las descripciones van escapadas), así que carga igual en
  5.1 y en 7, con BOM o sin él y con cualquier página de códigos de la consola.
- **Límite de Windows PowerShell 5.1**: el motor no llama al completador cuando la palabra es `-` o
  `--` a secas, así que Tab tras `--` no ofrece nada. Escribe al menos una letra (`--r` + Tab →
  `--role`). En `pwsh` 7 no pasa.

### zsh

- El script necesita el sistema de completado de zsh (`compinit`). Si tu `.zshrc` no lo carga (el
  zsh por defecto de macOS no siempre lo hace; Oh My Zsh sí), el propio script lo carga con
  `compinit -i` antes de registrarse.
- El fichero `_local-delegate` vale también para `fpath`, si prefieres esa forma a `source`. En ese
  caso, `compinit` cachea las funciones en `~/.zcompdump`: tras regenerar el fichero, borra
  `~/.zcompdump*` y abre un shell nuevo. Con el bloque de `install` (que hace `source`) no hace
  falta.

### bash en macOS

macOS trae bash 3.2 y el script es compatible con él (no usa arrays asociativos, `compopt` ni
`mapfile`). Como `auto` en macOS solo elige zsh, pídelo explícito:
`local-delegate install --shell-completion bash`, que escribe el bloque en `~/.bash_profile`.

### Idioma y versión: regenerar con `update`

Las descripciones que enseñan PowerShell y zsh salen en el **idioma configurado en el momento de
generar** el fichero (el de `language.json`, ver [Idioma](Language.md)); bash no muestra
descripciones. Y el fichero refleja los subcomandos y opciones de la versión que lo generó. Tras
**cambiar de idioma o de versión**, regenera:

```bash
local-delegate update
```

`update` reescribe los ficheros listados en el manifiesto que no coincidan con lo que generaría
ahora, y apunta en el manifiesto el idioma y la versión nuevos. Lo hace aunque no haya ningún
cliente instalado. No crea ficheros para shells que no instalaste, no repone uno que hayas borrado
(eso es `install --shell-completion`) ni toca perfiles. Abre un shell nuevo para que cargue el
fichero regenerado.

`local-delegate doctor` lo vigila con el check «autocompletado del shell» (ver
[la tabla de checks](#comprobar-la-instalación-local-delegate-doctor)): sin nada instalado da
`[ OK ]` «no instalado (opcional)»; un fichero de otra versión o distinto, `warn` con
`local-delegate update`; un fichero ausente, un bloque borrado del perfil o ficheros sin manifiesto,
`warn` con `local-delegate install --shell-completion`. Compara en el idioma del manifiesto, así que
su veredicto no cambia con el idioma de la sesión.

### Quitarlo

```bash
local-delegate uninstall --shell-completion            # solo el autocompletado, de todos los shells
local-delegate uninstall --shell-completion zsh        # solo el de zsh
local-delegate uninstall                               # todo, autocompletado incluido
```

- `uninstall --shell-completion` no toca clientes (hooks, skill, memoria, MCP). Con `--clients` o
  `--target` explícitos, quita el autocompletado **y** esos clientes.
- Un `uninstall` **sin restricciones** también lo quita. Uno **restringido** —`--clients codex`,
  `--no-hooks` y demás— lo deja intacto. `--no-client-cli`, `--agents`, `--dry-run`, `--python` y
  `--home` no cuentan como restricción.
- Quita el bloque de los perfiles del manifiesto y de los perfiles candidatos que existan (así
  limpia aunque falte el manifiesto), borra los ficheros, el manifiesto y el directorio
  `completion/` si queda vacío. El perfil vuelve **byte a byte** a como estaba; si `install` lo creó
  y queda vacío, se borra (y su carpeta, si también la creó).
- `--dry-run` enseña cada acción, con el texto literal del bloque, sin escribir.

### Solo con el comando instalado

El completado se engancha al comando `local-delegate` (o `local-delegate-mcp`) que está en el
PATH, es decir, al que deja `uv tool install local-delegate-mcp`. Con `uvx local-delegate-mcp …` el
comando que tecleas es `uvx`, así que no hay nada que completar.

Para decidir entre un backend local, una API de pago o una GPU alquilada, y qué sale de la máquina
en cada caso, lee [Local, API o GPU alquilada](Cloud-or-local.md). Los comandos `install --provider`
y `--backend-kind` que aparecen allí son los de esta página.

## Caso Mac → PC (backend remoto)

En la Mac, con el MCP local y la inferencia en la PC:

```bash
uvx local-delegate-mcp install \
  --base-url "https://PC_MAGICDNS:9292/v1" \
  --api-key-env \
  --pin-version 0.14.0
```

Los `path` se siguen leyendo en la Mac (que es lo que conserva el ahorro de contexto) y el
dashboard marcará esas delegaciones como **cómputo remoto**. Ver
[Backend remoto Mac → PC](./Remote-backend.md).

## Después de instalar

`install` termina imprimiendo el estado real del andamiaje —los mismos checks que el `doctor`,
con el mismo formato—, así que ya no hace falta ejecutarlo aparte para saber cómo quedó. Ese
reporte es informativo: **no** cambia el exit code, porque tras un install correcto quedan avisos
legítimos (el CLI fuera del PATH si se instaló con `uvx`, o un cliente que no está).

Reinicia el cliente. Verifica con:

- `local-delegate doctor` → comprueba de una vez las cuarenta y cinco piezas (ver abajo), incluidos el
  daemon y el backend, que el reporte de `install` no mira a propósito.
- `local_status` → backend, catálogo y si el cómputo es local o remoto.
- Un prompt tipo "resume este archivo en cinco viñetas" → debe aparecer la sugerencia del hook.
- `local-delegate panel` → abre el panel de ahorro con la sesión iniciada.

**Puerta de política.** Si hay una extensión que evalúa políticas, una extensión que no cargó o la
política es obligatoria en la máquina, `install` y `update` registran además un hook en Claude Code y
en Codex (este se aprueba en `/hooks`) que consulta `.local-delegate-policy.toml` antes de leer un
fichero, sea cual sea la selección de componentes; `uninstall` lo quita. Ver
[Extensiones](Extensions.md) y [Seguridad](Security.md).

**Paquetes añadidos.** Si instalaste extensiones con `uv tool install … --with`, `update` las
conserva al reinstalar.

## Plazos de los clientes MCP

Una delegación puede sumar **espera de turno** (el daemon reparte el backend entre los modelos que
chocan, ver [Tools](Tools.md#turno-dos-tools-que-no-se-quitan-el-modelo)) e inferencia, y una
operación de muchos trozos ya tarda minutos. Los clientes tienen sus propios plazos para una tool
MCP, y `install` **no** los sube (pero conserva el que pongas, ver abajo). Consultados el 2026-10-07 en la documentación oficial de cada
uno:

| Cliente | Plazo | Por defecto | Cómo se sube |
|---|---|---|---|
| Claude Code | total por llamada | 28 h si `MCP_TOOL_TIMEOUT` no está puesta | `MCP_TOOL_TIMEOUT` (ms, global) o `timeout` (ms) en la entrada del servidor, que gana a la variable |
| Claude Code | **inactividad** | **5 min** en HTTP (el daemon); 30 min en stdio | `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT` (ms; `0` lo desactiva). Un `timeout` por servidor ≥ 1000 hace de suelo |
| Claude Code | arranque | el mayor de 60 s, el plazo de tool del servidor y `MCP_TIMEOUT` | `MCP_TIMEOUT` (ms) |
| Codex | **total por llamada** | **60 s** | `tool_timeout_sec` en `[mcp_servers.local-delegate]` de `~/.codex/config.toml` |
| Codex | arranque | 10 s | `startup_timeout_sec` (o `startup_timeout_ms`) |

Las dos esperas en negrita son menores que lo que puede durar una operación con turno: en Codex se
corta **todo lo que pase de 60 s**, y en Claude Code, contra el daemon, una llamada que pase **5 min
sin respuesta ni notificación de progreso**. Si te pasa, súbelas.

**`install` y `update` conservan el plazo que pongas en la entrada `local-delegate`** (desde la
versión siguiente a la 0.33.0; antes se lo llevaban al reescribirla). Lo leen de la entrada que ya
hay y lo vuelven a escribir tal cual, en `stdio` y en `http`, también si cambias de modo. Si no
pusiste ninguno, no añaden ninguno. Se conservan estas claves:

| Cliente | Claves que se conservan |
|---|---|
| Claude Code (`~/.claude.json`) | `timeout` |
| Codex (`~/.codex/config.toml`) | `tool_timeout_sec`, `startup_timeout_sec` y `startup_timeout_ms` |
| opencode (`opencode.json`/`.jsonc`) | `timeout` |

`local-delegate doctor` enseña el plazo puesto en la línea de cada entrada (por ejemplo
`(http, plazo tool_timeout_sec = 900)`), y el `--dry-run` de `install` avisa de que lo conserva.

- **Claude Code**: pon `"timeout"` (ms) en la entrada, o usa la variable
  `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT` (ms) en el entorno del cliente, por ejemplo
  `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT=900000` en el bloque `env` de `~/.claude/settings.json`.
- **Codex**: añade **esta línea** a tu bloque `[mcp_servers.local-delegate]` de
  `~/.codex/config.toml`, sin tocar el resto (en modo HTTP, el bloque que escribe `install`
  arranca el puente, que es quien lleva el token):

  ```toml
  # local-delegate:begin
  [mcp_servers.local-delegate]
  command = "C:\\…\\local-delegate.exe"
  args = ["desktop-bridge"]
  tool_timeout_sec = 900          # ← la línea que añades
  # local-delegate:end
  ```

  El siguiente `install` la mueve al final del bloque y le quita el comentario, pero conserva el
  valor.
- **opencode**: con un `timeout` en la entrada, `install` no la registra con `opencode mcp add`
  (no tiene opción para el plazo) sino escribiendo el fichero. Si el fichero tiene comentarios no
  lo reescribe: avisa y deja la entrada como estaba, con su plazo.

El plazo total de Claude Code no se extiende con notificaciones de progreso; el de inactividad sí
las cuenta como actividad. No está documentado qué
ve el modelo en Codex cuando vence el plazo, ni si cancela la petición en el servidor.

## llama-swap: residencia y grupos (`[llamaswap]`)

Con el extra `[llamaswap]` hay tres comandos sobre el `config.yaml` de llama-swap. Ninguno corre
solo: el paquete no toca la config por su cuenta.

```bash
local-delegate llamaswap residency                     # muestra; no escribe
local-delegate llamaswap residency --none --ttl gemma3-4b=120
local-delegate llamaswap residency --pin gemma3-4b --vram-gb 16 \
  --vram-model gemma3-4b=<GiB> --vram-model gemma4-26b-a4b=<GiB>   # residencia opt-in, cifras medidas
local-delegate llamaswap residency --restore config.yaml.20261007-120000.bak
local-delegate check-llamaswap --config config.yaml --vram-gb 16
local-delegate init-llamaswap --config config.yaml --swap gemma3-4b,gemma4-26b-a4b --vram-gb 16
```

- **`llamaswap residency`** sin opciones dice, por modelo, su grupo, `swap`/`exclusive`/`persistent`,
  el **TTL efectivo** (un `ttl` ausente o `-1` vale `globalTTL`, que por defecto es 0) y si está en
  `hooks.on_startup.preload`, y el veredicto: «sin residente (recomendado)» o «residente: X» por cada
  modelo con TTL efectivo 0. La config sale de `--config`, si no de `LLAMASWAP_CONFIG`, si no de la
  que usa el daemon. `--none` deja la config sin residente (mueve los miembros de los grupos
  `persistent` al grupo `swap` y pide `--ttl` para los de TTL 0); `--pin MODEL` es la **residencia
  opt-in** (grupo `persistent`, `ttl: 0`), que retiene VRAM para siempre y se niega si no cabe con
  el peor caso del resto (`--vram-gb` − `--reserve-gb`, 2 por defecto). Hoy **pide `--vram-model
  ID=GiB` para cada modelo implicado**: el estimador con `-ncmoe` no pasó su control con los modelos
  medidos (sobrestima el KV cache de los Gemma) y no se usa para decidir; `--ttl MODEL=SECONDS` cambia un TTL; `--restore BAK` vuelve a una copia.
  Escribe **solo las líneas que cambian**, deja antes una copia `<config>.<AAAAMMDD-HHMMSS>.bak`,
  reemplaza de forma atómica y no escribe con delegaciones o peticiones en curso salvo `--now`
  (`--dry-run` enseña las líneas que cambiarían). Qué dice después sobre la recarga, en
  [Troubleshooting](Troubleshooting.md#llamaswap-residency-no-escribe-o-dice-qué-hizo-llama-swap).
- **`init-llamaswap`** ya no recomienda residente: `--resident` es la residencia opt-in y
  `--ttl-resident` vale 0 por defecto (con `persistent` y TTL mayor que 0 no hay residencia de
  verdad). Con `--force`, la copia deja de ser un `.bak` fijo y lleva fecha, como la de
  `residency`.
- **El estimador de VRAM** que comparten `check-llamaswap`, `init-llamaswap` y `--pin` suma el
  fichero de `--mmproj`, resta con `-ncmoe`/`--n-cpu-moe N` los tensores de expertos de las capas
  `i < N` (que van a RAM) y trata un `--mmproj` que no existe como **error de estimación** (código 2)
  en vez de ignorarlo.

## El mod del plugin

Desde la 0.40, el plugin de Claude Code trae, además de los hooks, un **mod**: código que corre
dentro de Claude Code (`register.js`, declarado en `hooks/hooks.json` bajo `modules`). Está hecho
de **piezas**, cada una con su interruptor en la `userConfig` del plugin:

| Pieza | Interruptor | Qué hace |
|---|---|---|
| tools fijas | `pinned_tools` (lista) | saca de ToolSearch las tools de local-delegate de la lista, para que el modelo las vea sin buscarlas. Vacía por defecto (ver la [medición de control](Savings-and-metrics.md#medición-de-control-de-una-instalación-limpia)); cada tool que añadas deja unos 500 tokens en el prompt. Lista vacía = apagado. Solo admite tools `mcp__local-delegate__*` |
| comandos | `commands_enabled` | `/local-summarize`, `/local-commit` y `/local-lint` sin turno del modelo |
| banda de estado | `status_enabled`, `status_style` (`bar` o `line`) | En la terminal, con `bar` (por defecto), una sola fila con el fondo de los mensajes del tema: una etiqueta de estado en vídeo inverso (` ● LISTO `, ` ◐ DELEGANDO `, ` ◔ CARGANDO `, ` ○ CAÍDO `, ` ◌ SIN DATOS `, ` ○ SIN SERVICIO `), el modelo atenuado, la tool en curso con su trozo (`7/9`) y lo que lleva (`4 s`, `3 min 16 s`; la más antigua de las que procesa el backend y `+N` si hay varias; si ninguna está en el backend, la más antigua en cola con «en cola» delante del tiempo, o «dividiendo» si divide un trozo cortado: `local_summarize · en cola · 4 min 0 s`; con las partes ya conocidas, `local_summarize 3/4 · dividido en 3 · parte 2 · 3 min 16 s`, en inglés `split in 3 · part 2`), las delegaciones y los tokens ahorrados de **esa** sesión según el daemon (`/api/stats?session=`, `/api/backend`, `/api/inflight?session=`), el coste equivalente si `recompute-cost` dejó la cifra y, a la derecha, el modo de lectura (`lecturas: pregunta` con diálogo, `lecturas: resume solo` sin él) si `read_mod_enabled` está activo; con `line`, una raya `─` atenuada sobre una línea (`local-delegate · ● qwen3-8b listo · 3 delegaciones · 12,3k tokens ahorrados ≈ $0,18 · lecturas: pregunta`). Solo la sesión que lanzó la delegación la ve en curso: si el backend trabaja para otra sesión, la banda dice ` ● LISTO ` y, atenuado, «en uso por otra sesión», sin tool, tiempo ni trozos. Sin filas vacías. En Claude Desktop, una sola línea de texto en dos tonos, como las de la propia app (`local-delegate · ● Listo · qwen3-8b · 3 delegaciones · 12,3k tokens ahorrados ≈ $0,18`), con el color solo en el punto y el modo de lectura atenuado a la derecha; sin píldora ni enlace al panel. Se refresca sin esperar al turno: cada segundo mientras hay una delegación en curso o un modelo cargando, cada 30 s si no (solo HTTP al daemon), y al acabar una llamada a una tool de local-delegate. Desde la 0.50.0 (#612) el estado del backend sigue la regla del panel con el mismo código: un fallo tras un sondeo bueno conserva lo que se veía, solo el segundo fallo seguido es ` ○ CAÍDO `, y tras un fallo el sondeo siguiente llega al segundo (con la caída confirmada, cada 30 s). Mientras llama-swap arranca un modelo (`starting` en `/running`) y esta sesión no delega, dice ` ◔ CARGANDO ` con ese modelo (` ◔ LOADING ` en inglés), también cuando `/v1/models` falla con el backend atendiendo la conexión: el daemon pide entonces `/running` igual (#628). Con el backend apagado, sin ruta, sin DNS o con la credencial rechazada no lo pide, y la caída llega en los mismos dos sondeos. Sin token no dibuja nada. Se aparta ante una encuesta y quita primero lo menos importante si no cabe. No repite la cuota de Claude (la da la status line) ni usa `$.ui.status`, que Claude Code pinta con ⚠ amarillo |
| lectura | `read_mod_enabled` (encendido desde la 0.41) | resume la prosa grande (`.md`, `.txt`, `.markdown`, `.rst` por encima de `LD_HOOK_READ_SUGGEST_KB`) con `local_summarize` cuando la capa que bloquea está encendida; el código, la config y los datos pasan literales. Con diálogo pregunta, sin diálogo resume solo. Mientras actúa en una sesión, los hooks de lectura de esa sesión se apartan (ver abajo) |

Una pieza se apaga desde el menú de configuración de Claude Code (cada opción del plugin es una
fila), **no** con `claude plugin disable`, que apaga también los hooks.

Lo que el mod promete (y comprueban `tests/test_mod_static.py` y `claude plugin test`):

- Solo lee el secreto `LOCAL_DELEGATE_WEB_TOKEN`, y nunca lo escribe en un log, en la barra ni en el
  latido. Las demás variables que lee solo dicen dónde está la carpeta de datos del plugin
  (`CLAUDE_CONFIG_DIR`, `USERPROFILE`/`HOME`) y quién abrió la sesión (`CLAUDE_CODE_ENTRYPOINT`).
- Solo habla con el daemon en `http://127.0.0.1:9393`. Un daemon en otro puerto
  (`LOCAL_DELEGATE_WEB_PORT`) queda fuera del alcance del mod; los hooks y el MCP no cambian.
- Si una pieza falla, las demás siguen; si el mod entero no carga, los hooks y el MCP siguen.

`register.js` **no se versiona**: lo genera `scripts/build_mod.py` a partir de `mod/*.js` (el motor
rechaza el `import()` dinámico y solo deja pasar `$` a funciones del mismo fichero, así que pega
en él las piezas presentes y registra cada una dentro de su propio `try`). Lo corren el CI y el empaquetado antes de validar,
probar o construir la rueda. Para probar el mod en local:

```bash
uv run python scripts/build_mod.py
claude plugin validate --strict src/local_delegate/resources/claude-plugin/local-delegate
claude plugin test src/local_delegate/resources/claude-plugin/local-delegate
```

## Hooks de Codex

Con Codex instalado (o `--clients codex`), `install` añade a `~/.codex/hooks.json` cuatro hooks: dos consultivos y uno que solo anota (issue #669), y el del resumen de lecturas y el guard de escritura (issue #670):

| Evento de Codex | Hook | Qué hace |
|---|---|---|
| `UserPromptSubmit` | `codex-prompt` | si el prompt es claramente mecánico (resumir, extraer, traducir…), le dice al modelo de qué tipo es y que evalúe la tool `local_*` específica con `path`; si no, calla |
| `SubagentStart` | `codex-subagent-start` | le dice a cada subagente cómo usar las `local_*` con `path` ante un archivo grande |
| `PreToolUse` (Bash, `apply_patch` y lecturas MCP) | `codex-tool-guard` | da el resumen local en lugar de una lectura grande de prosa por shell, lleva la cuenta de las lecturas por rangos y rechaza editar un fichero leído solo resumido hasta que leas literal el tramo; ver [Resumen de lecturas y guard de escritura](#resumen-de-lecturas-y-guard-de-escritura-en-codex) |
| `PreToolUse`, matcher `^mcp__local[-_]delegate__` | `codex-mcp-call` | antes de cada llamada a una tool de `local-delegate`, también las anidadas de *code mode*, deja una nota con el modelo de Codex, si la pide un subagente (y su tipo) y la clave de un solo sentido de la sesión; no imprime nada ni bloquea |

**Qué no cubre todavía.** La interfaz y los comandos sin modelo, #671. El matcher de
`codex-mcp-call` va anclado (`^`) y acepta el nombre del servidor con `-` o con `_`, porque Codex
puede sanear el guion; el propio hook vuelve a mirar el nombre de la tool, así que un matcher
ensanchado a mano no anota llamadas de otros servidores.

**Telemetría global y atribución por sesión.** El daemon cuenta todas las delegaciones, vengan de
donde vengan: en el log de uso las de Codex salen con su cliente (`codex-mcp-client`) y fuera del
coste equivalente. La **atribución por sesión** dice además de qué sesión de Codex vino cada una:
el servidor lee del `_meta` de cada llamada `callId` y `sessionId` (solo si el cliente es
`codex-mcp-client`; la sesión, solo en hash) y, con la nota de `codex-mcp-call`, el hilo, el tipo
de agente y el modelo. Sin el hook aprobado la fila tiene igual su sesión. Qué campos lleva la fila
y dónde se ven: [Savings & metrics](Savings-and-metrics.md#delegaciones-de-codex). Ningún hook de
Codex escribe en la telemetría de hooks (la serie de la ventana de medición es de Claude Code);
cada despacho solo deja la hora en `codex-hooks-seen.json`, sin nada del prompt ni de la llamada.

**Cómo conviven con los tuyos.** Un grupo es nuestro solo si tiene un único manejador `command`,
sin `commandWindows` ni `command_windows`, cuyo comando es solo el intérprete seguido de `-I -m local_delegate.hook codex-<nombre>`. Los tuyos no
se tocan ni cambian de posición, y eso importa: Codex guarda cada aprobación bajo
`"<ruta>:<evento>:<grupo>:<manejador>"`, así que mover un grupo le quitaría la aprobación. Por eso
`uninstall` deja un grupo vacío (`{"hooks": []}`) donde estaba uno nuestro si hay grupos tuyos
detrás (Codex lo cuenta y no carga nada), y lo quita si es el último; y una nueva instalación
vuelve a ocupar ese hueco, con lo que, si el hook no cambió, la aprobación anterior vuelve a
valer. `install` guarda `hooks.json.bak` la primera vez que toca un fichero que ya existía, conserva
su final de línea y no escribe (y lo dice) si Codex lo rechazaría entero: una clave que no conoce o
una marca BOM al principio, que Codex no se salta. Quitar los hooks no toca `config.toml` ni tus aprobaciones de `[hooks.state]`.

**La línea en Windows.** Codex lanza cada hook con la shell de la sesión, que en Windows es
PowerShell (`pwsh -NoProfile -Command <línea>`), o cmd o bash si es la que usa. Por eso la ruta del
intérprete va sin comillas, con `/`, que vale en las tres; si lleva espacios u otros caracteres
especiales, se escribe su nombre corto 8.3, y si la unidad no los tiene, `& '<ruta>'`, que solo
entiende PowerShell. Hasta la 0.54.0 la ruta iba entre comillas y PowerShell no la arrancaba
(#718): `doctor` lo avisa, y tras `local-delegate update` hay que aprobar otra vez los hooks en
`/hooks`.

**El intérprete.** El comando lleva la ruta del Python de la instalación por `uv tool`, que no
cambia al actualizar con `uv tool upgrade`, y no lleva la versión: así una actualización no obliga
a aprobar otra vez. Con `uvx`, una instalación editable o un `.venv`, `install` no los escribe y
dice por qué.

**Aprobarlos (lo haces tú, una vez).** Codex no ejecuta ningún hook sin tu aprobación, y
`local-delegate` no la escribe por ti:

1. `local-delegate install --clients codex`, con `local-delegate` instalado por `uv tool`.
2. Abre Codex y escribe `/hooks`. Aparecen `codex-prompt`, `codex-subagent-start`,
   `codex-tool-guard` y `codex-mcp-call` como pendientes de revisar; apruébalos.
3. Escribe un prompt mecánico, por ejemplo «resume este fichero en cinco viñetas»: el modelo
   recibe el aviso. Pídele luego algo que lance un subagente, para `codex-subagent-start`, y
   que delegue algo en una tool `local_*`, para `codex-mcp-call`.
4. `local-delegate doctor`: la línea «hooks de local-delegate en Codex» dice «aprobados en
   /hooks: 4 de 4» y la hora en que vio despachar cada uno. Si tras aprobarlos dice «0 de 4»,
   es un fallo: avísalo.

Si ya tenías los primeros aprobados, `update` añade los que faltan (`codex-tool-guard`,
`codex-mcp-call`) sin moverlos (siguen aprobados) y en `/hooks` solo quedan pendientes los nuevos.

Si `doctor` dice que no son los de esta versión, `local-delegate update` los repone en su sitio y
hay que aprobarlos otra vez en `/hooks`.

### Resumen de lecturas y guard de escritura en Codex

`codex-tool-guard` hace en Codex lo que el mod de lectura hace en Claude Code (issue #670), por la
única vía que abre Codex CLI 0.169.0. Leído en su código (`openai/codex`, etiqueta `rust-v0.169.0`):

- **Lo que sí se puede.** Un hook `PreToolUse` que responde `permissionDecision: "deny"` impide que
  la herramienta se ejecute (`core/src/tools/registry.rs`, `apply_pre_tool_use`), y el modelo recibe
  `Command blocked by PreToolUse hook: <motivo>. Command: <comando>` (`core/src/hook_runtime.rs`).
  Ese motivo es el resumen: la lectura **no se ejecuta** y el texto del fichero **no entra** al
  contexto. Un `additionalContext` sin decisión llega como nota.
- **Lo que no.** `PostToolUse` no puede sustituir la salida de Bash (`updatedMCPToolOutput` está
  «unsupported» y falla en abierto, `hooks/src/events/post_tool_use.rs`) y, además, a esas alturas la
  lectura ya se ejecutó. Reescribir el comando (`updatedInput` con `allow`) a un `echo` del resumen se
  descartó: pasa por el sandbox y la aprobación del shell, y por el quoting de PowerShell. Codex no
  da a un hook ningún diálogo, así que no hay «resumir o leer entero»: se resume solo, como en una
  sesión de Claude Code sin diálogo. Sin caché de resúmenes: cada lectura resumida pide uno nuevo.

Qué hace, en el orden del mod:

| Llamada | Qué pasa |
|---|---|
| Lectura entera por shell (`cat`, `Get-Content`, `type`) de prosa por encima del umbral (`.md`, `.txt`, `.rst`, más de 8 KB) | se deniega con el resumen de `local_summarize` (pedido al daemon con `path`) como motivo, con una cabecera que dice que la lectura no se ejecutó, cuántas líneas puedes leer literales y con qué comando (`sed -n '1,120p'`, `Get-Content -TotalCount 120`); el fichero queda guardado |
| Un tramo (`sed -n 'A,Bp'`, `head -n`, `Get-Content -TotalCount`, `\| Select-Object -Skip N -First M`), o varios del mismo fichero en un comando | pasa y suma cada tramo; el que llevaría lo leído en la sesión al 80 % de sus líneas se resume (como leerlo entero) |
| Código, configuración, datos, prosa pequeña, un fichero corto (≤200 líneas y <32 KB) | pasa literal; un subagente que lee entero un fichero grande recibe la nota de localizar antes |
| `apply_patch` (`Update/Add/Delete File`, `Move to`) o escritura por shell sobre un fichero guardado (lista abajo) | se rechaza hasta que leas literal un tramo de ese fichero (con el interruptor de lectura apagado o el backend caído, también) |
| Comando compuesto (`;`, `&&`, `$(…)`) con otras órdenes, varios ficheros (`cat a.md b.md`) o una tubería que no elige líneas (`\| cat`, `\| grep`) | pasa (denegarlo quitaría también el resto) con la nota de usar `local_summarize`; lo que lee cuenta como lectura literal |
| Lectura por una tool MCP ajena (`read_text_file`, `read_note`…) de un fichero grande | pasa con esa misma nota; nunca se deniega, y tampoco levanta el guard ni suma tramos (el hook no ve qué parte del fichero devuelve) |

**Escrituras de shell que ve el guard** (#724). PowerShell: `Set-Content`, `Add-Content`,
`Out-File`, `Tee-Object`, `Clear-Content`, `New-Item` con `-Value` (o `-Force` sobre un fichero),
`Copy-Item`/`Move-Item` al fichero, y la API de .NET `[System.IO.File]`/`[IO.File]`/`[File]`
(`WriteAllText`, `WriteAllLines`, `WriteAllBytes`, `AppendAllText`, `AppendAllLines`, `Create`,
`CreateText`, `AppendText`, `OpenWrite`; `Copy`, `Move` y `Replace` sobre el destino), con la ruta
literal, en una variable o dentro de `(Resolve-Path …)`/`(Convert-Path …)` (también con `.Path`,
`.ProviderPath` o `.FullName`). cmd: `>`, `>>`, `copy`, `move`. bash: `>`, `>>`, `tee`, `sed -i`,
`cp`, `mv`. También tras `$null = …`, dentro de un bloque `{ … }` y de `cmd /c`/`/k`, `bash -c`
(`-lc`…) o `powershell`/`pwsh -Command`. Una variable cuenta si la misma orden le da un solo valor
literal (`$p = 'x.md'`, `p=x.md`). Una lectura literal dentro de `cmd /c`, `bash -c` o
`powershell -Command` levanta el guard, salvo si su salida sigue por una tubería o va a un fichero.

**Lo que no ve, y pasa** (mismo criterio que el resto del hook: ante la duda, no bloquea): una ruta
que no se puede saber sin ejecutar (`Join-Path`, `"$dir\x.md"`, una variable asignada a una
expresión como `$p = (Resolve-Path x.md).Path` o `$p = Convert-Path x.md`, con dos valores, o
ligada por un bucle, `read`, `param`, `function`, `Set-Variable`, `-OutVariable` o `[ref]`), una
ruta relativa de .NET tras un `cd`/`Set-Location`/`Push-Location` (.NET la resuelve contra la
carpeta del proceso), el texto entre comillas o en un comentario (`Write-Output "[IO.File]::…"`),
`-EncodedCommand`, `powershell 'orden'` sin `-Command`, `pwsh -cwa`, los parámetros con dos puntos
o abreviados (`-Value:x`, `-Fo`), `StreamWriter`/`New-Object`, `[IO.File]::Open(…)` con modo, una
escritura de .NET anidada en los argumentos de otra, `perl -i`, `python -c "open(…, 'w')"`, `dd`,
`truncate` y los borrados (`rm`, `Remove-Item`, que no editan a partir del resumen).

**Fallo en abierto.** Si el daemon no termina en 150 s (en total, no por petición), el backend
está marcado caído, el resumen
viene vacío, con `[local-delegate error]`, con el aviso de llamada movida a segundo plano o con un
aviso de salida cortada o de presupuesto de tiempo, la lectura pasa tal cual y el fichero no queda
guardado. El `timeout` del hook es 180 s: si Codex lo corta, también deja pasar la lectura. El guard
no depende del backend. `LD_HOOK_ENABLED=0` apaga el hook entero, y el interruptor de lectura de
siempre (`LD_HOOK_READ_ENABLED`, `LD_HOOK_READ_BLOCK`, `~/.claude/local-delegate-block-off`) decide
si resume, igual que en Claude Code.

**Alcance y estado.** El guard y la cuenta de líneas son de cada agente: el hilo principal por un
lado y cada subagente (`agent_id`) por otro, así que el resumen de un subagente no impide editar al
principal ni al revés. Se guardan en `<datos>/codex-read/<session_id>.jsonl` (solo rutas, tramos y
marcas, nunca contenido), así que sobreviven a reanudar la sesión; el de una sesión sin uso en 30
días se borra al empezar otra. Una lectura literal por shell levanta el guard en el momento de
permitirla, también con el interruptor apagado: entera o un tramo cuentan, una parcial (`tail`,
`| grep`) solo levanta, y una búsqueda (`grep x f`) no. El resumen sale en el log de uso con el cliente
`local-delegate-codex-read`, fuera del coste equivalente.

**Coste.** El hook arranca un proceso de Python en cada llamada a Bash (unos 0,12 s medidos en
Windows); en el hilo principal, un comando que no nombra un fichero de prosa y una sesión sin estado
salen antes de cargar el clasificador.

**Prueba en vivo (la haces tú: los tests no pueden abrir un Codex con tu cuenta).**

1. Instala la rama con `uv tool`, `local-delegate install --clients codex` y aprueba
   `codex-tool-guard` en `/hooks`. Con el daemon y el backend en marcha.
2. Crea un `centinela.md` de prosa de más de 8 KB con una palabra rara solo a mitad del texto (por
   ejemplo `ZEBRA-4417`) y pide a Codex «lee centinela.md con cat y dime de qué trata». Debe responder
   con el resumen y el aviso de `/hooks` de que la orden se bloqueó. Pregúntale luego qué palabra rara
   hay a mitad del fichero: no debe saberla. En el transcript de la sesión (`~/.codex/sessions/…`) la
   palabra no debe aparecer.
3. Pídele que cambie una línea de `centinela.md`: el `apply_patch` se rechaza con el aviso de leer un
   tramo. Que lea `sed -n '1,40p' centinela.md` (o `Get-Content -TotalCount 40`) y repita: ahora pasa.
4. Con el daemon parado, repite el punto 2: Codex lee el fichero entero (la lectura pasa).
5. Si en el punto 2 no se resume nada, añade a mano un grupo tuyo de `PreToolUse` con matcher `Bash`
   que vuelque su entrada a un fichero (`python -c "import sys; open(r'C:/tmp/pre.json','wb').write(sys.stdin.buffer.read())"`),
   repite y adjunta ese JSON al issue: es el payload real de Windows que los tests no tienen.

## Comprobar la instalación: `local-delegate doctor`

`install` escribe; `doctor` **solo mira**. Recorre el registro único de comprobaciones
([`checks.py`](../../src/local_delegate/checks.py)) —la misma definición de «estar a punto» que
usarán el resto de los subcomandos— y no escribe nada, ni en tu HOME ni en la configuración de
ningún cliente.

```bash
local-delegate doctor
local-delegate doctor --online       # además compara versiones del backend con GitHub
local-delegate doctor --home /tmp/x  # diagnostica contra un HOME simulado (solo lectura)
```

| Grupo | Comprobación | Qué mira |
|---|---|---|
| Entorno | CLI local-delegate | que el comando exista en el PATH — con `uvx` **no queda instalado** |
| Entorno | versión publicada | la instalada vs la última en PyPI, para que una instalación vieja no pase el diagnóstico en silencio |
| Entorno | clientes | si existen `~/.claude`, `~/.codex` y `~/.config/opencode` |
| Entorno | avisos de configuración | si el puerto está fuera de loopback (`LOCAL_DELEGATE_WEB_HOST`) sin token del puerto (error: el daemon y el panel se niegan a escuchar así), si escucha fuera de loopback con token y sin `LOCAL_DELEGATE_ALLOWED_DIRS`, y si alguna variable numérica de `config` está mal escrita (`LOCAL_DELEGATE_TIMEOUT=30s`) y cayó en silencio al valor por defecto. Solo lee la configuración; da aviso con el nombre de la variable y el valor que se usa (nunca el valor escrito si el nombre lleva `KEY`, `TOKEN` o `PASSWORD`). `local_status` muestra los mismos avisos |
| Entorno | clientes MCP observados | con qué clientes se ha **hablado** de verdad: versión, revisión de protocolo negociada y si declaran `elicitation` (o sea, si las tools pueden preguntarles en vez de fallar). Sale de `clients.jsonl`, en `LOG_DIR`, y es **informativo**: nunca sube el exit code. Las versiones de un mismo cliente salen en una sola entrada con cuántas versiones anteriores hubo (también las que `mcp-remote` escribe en el nombre, `… (via mcp-remote 0.8.2)`), y los clientes de prueba conocidos (`attribution.TEST_CLIENTS`: `mcp`, `probe`, `t`, `mcp-remote-fallback-test`, `local-delegate-cli`) van aparte, en una línea propia |
| Entorno | nombres obsoletos | nombres del registro de obsoletos que siguen puestos: variables en la shell o en el `env` de `~/.claude/settings.json` y de `settings.local.json`, el `env` de nuestro MCP en `~/.claude.json` (usuario y proyectos), ficheros interruptor viejos en `~/.claude` y lo que la telemetría de los hooks dice que leyeron. El aviso dice el nombre por el que cambiarlo: sin él, quien lo tuviera puesto seguiría creyendo que configura algo. Es un aviso, no un fallo. Lo que solo ve el daemon lo dice `local_status`. Desde la 0.41.0 el registro está vacío: los siete nombres retirados en la 0.38.0 dejaron de avisarse (ver [Configuración](Configuration.md#nombres-retirados-en-la-0380)), y desde entonces solo avisa de `LOCAL_DELEGATE_WEB_FONTS`, retirada con el panel anterior |
| Entorno | settings.json de Claude Code | dos avisos sobre `~/.claude/settings.json`, que solo aparecen si hay algo que avisar. `warn` si el fichero **no es UTF-8 válido** aunque su contenido sea un JSON correcto, con la ruta y el byte que falla: los demás checks lo leen sustituyendo los caracteres que no entienden y no lo notarían (un UTF-8 con BOM sí es válido). Y `warn` si queda la **copia que deja la migración de nombres retirados** (`settings.json.retired-names.bak` o sus variantes con fecha, `….retired-names.<AAAAMMDDhhmmss>.bak`): da su ruta, avisa de que puede contener claves del `env` y sugiere borrarla cuando compruebes que la migración quedó bien; nunca muestra su contenido, y el aviso desaparece al borrarla. Sin `~/.claude`, `unknown` como los demás checks de Claude Code |
| Entorno | cadenas de respaldo | que cada `LOCAL_DELEGATE_FALLBACK_<ROL>` nombre solo roles (`mechanical`, `long`, `code`), el paso `loaded` o modelos del catálogo de texto —lo que no, se ignora al delegar y un rol se queda sin el respaldo que creías—; `warn` también si una variable usa `residente` o `resident`, que siguen valiendo como sinónimos obsoletos de `loaded`. Con todo bien, dice «sin residente» o «residente: X» según la config de llama-swap tenga algún modelo con TTL efectivo 0 |
| Entorno | coste y relleno | si la cifra de coste es de fiar y si se está perdiendo histórico. Lee `cost-aggregates.json` (o `coste-agregados.json` de una versión anterior, si aún no hay nuevo), el log de uso y los `attribution-AAAAMM.json` de `LOG_DIR` (o los `atribucion-AAAAMM.json` de una versión anterior, si de ese mes aún no hay nuevo), y `cleanupPeriodDays` de `~/.claude/settings.json`; **nunca** los transcripts. `warn` si hay delegaciones pendientes de relleno con más de `cleanupPeriodDays` − 10 días (30 si no está puesto: avisa a los 20), aunque `local-delegate recompute-cost` no se haya lanzado nunca, porque Claude Code borra los transcripts a ese plazo y con ellos el relleno; `warn` también si el último cotejo de la tabla de precios contra lo que cobra Claude Code falló, nombrando los modelos sin precio; `ok` si cuadró; `unknown` sin cotejo (máquina sin transcripts o comando nunca lanzado). Nunca `missing` |
| Entorno | interruptor general de la delegación | si la delegación está apagada a propósito con `local-delegate off`. Solo lee `delegation-off.json` en la carpeta de datos por defecto, que no sigue a `LOCAL_DELEGATE_LOG_DIR` para que la CLI, el daemon, los hooks y el mod miren el mismo fichero; apagada da aviso con la hora y la pista `local-delegate on`. Con el fichero presente no delega nadie: ni los hooks, ni el mod, ni el servidor, en ningún cliente. Avisa también de una copia vieja en la carpeta del log, que ya no cuenta y que `local-delegate on` borra |
| Entorno | ventanas de prueba | si `LOG_DIR/test-windows.json` (las ventanas que marca `local-delegate test-window`) se puede leer y si alguna ventana se quedó abierta. `warn` si el fichero es ilegible (con el motivo: entonces no se aparta ninguna prueba por ventana), si hay entradas ignoradas (cuántas) o si una ventana lleva abierta más de 12 h, con la orden `local-delegate test-window stop <id>` para cerrarla; `ok` sin ventanas o con todas cerradas. Nunca `missing`: una ventana mal puesta no rompe el MCP, solo aparta filas del panel |
| Entorno | restos con nombres antiguos | ficheros de la carpeta de datos con nombre antiguo que ya tienen su fichero nuevo y nadie lee (`atribucion-AAAAMM.json`, `coste-agregados.json`, `enfriamiento.json` y su `.lock`, `enfriamiento-eventos.jsonl`), con su tamaño. `[WARN]`; `local-delegate doctor --archive-legacy` los mueve a `legacy-archive/<fecha>/` dentro de esa carpeta y **no borra nada**. Sin el fichero nuevo no avisa: la migración aún lee el viejo |
| Andamiaje | hooks copiados | con la entrega por **plugin**, que esa carpeta esté vacía o no exista (un script ahí ya no lo ejecuta nadie: `[WARN]`, lo retira `update`). Con **settings**, los scripts en `~/.claude/hooks/local-delegate/`, y que sean **los del paquete instalado**, byte a byte. Actualizar el paquete no toca esa carpeta: con scripts de otra versión da `warn` y `update` los repone. Antes solo miraba los nombres, y unos hooks viejos pasaban por buenos |
| Andamiaje | hooks huérfanos | scripts nuestros sueltos en `~/.claude/hooks/` que dejó una instalación anterior; `install` los retira |
| Entorno | vía de entrega en Claude Code | cómo recibe Claude Code los hooks: `plugin` o `settings`, según `install-state.json` (en la carpeta de datos, junto a `language.json`). Sin ese fichero es una instalación anterior a la 0.40 y sale `[ -- ]`: `update` la pone al día. Dentro de WSL siempre es `settings` |
| Entorno | sello de instalación | la versión y la fecha con que se selló `install-state.json` contra la versión instalada. Si no coinciden, `[WARN]` y `local-delegate update` (o `install`) lo vuelve a sellar; los dos lo sellan al terminar aunque no cambie nada. Sin ese fichero, `[ -- ]` |
| Andamiaje | hooks registrados | entradas **nuestras** en `~/.claude/settings.json` (las ajenas no se cuentan). Con la entrega por **plugin** lo correcto es que **no** haya ninguna: los hooks vienen del plugin, y una nuestra en settings correría dos veces (`[WARN]`, lo arregla `update`) |
| Andamiaje | intérprete de los hooks del plugin | solo con el plugin: que la opción `ld_bin` del plugin (`pluginConfigs` de `~/.claude/settings.json`) exista (`[FALT]` si no) y sea el intérprete del entorno de `uv tool` de **esta** versión (`[WARN]` si apunta a otro). Un `ld_bin` que no existe deja los hooks sin actuar y sin avisar, porque nunca bloquean |
| Andamiaje | hooks duplicados | hooks nuestros en `~/.claude/settings.json` **y** el plugin habilitado a la vez (`enabledPlugins`): cada evento corre dos veces. Pasa si se baja a la 0.39 sin `uninstall` antes. `[WARN]`; `update` retira los de settings |
| Andamiaje | mod del plugin cargado | solo con el plugin: el **latido** que el mod escribe al iniciar cada sesión (`<config>/plugins/data/local-delegate-local-delegate/heartbeats/<sesión>.json`). Toma el más reciente y dice la sesión, la hora, la versión y el estado de cada pieza (`on`, `off`, `absent`, `failed`). `[WARN]` si no hay ninguno (el mod no cargó nunca), si el último tiene más de 7 días, si no se puede leer o si una pieza falló; lo arregla abrir una sesión nueva, y `claude --debug` dice por qué no cargó. Los hooks siguen funcionando aunque el mod no cargue |
| Andamiaje | mod de lectura y hooks de lectura coordinados | solo con el plugin y `read_mod_enabled` encendido (lo está si no se guardó en `false`): que el mod de lectura y un hook de lectura no actúen sobre la misma lectura, y que con la opción encendida alguno actúe. `[WARN]` si quedan hooks de lectura en `~/.claude/settings.json` (no ven la opción del plugin y no se apartan; lo arregla `update`) o si la capa activa del hook de lectura está apagada (el mod no actúa y el hook tampoco; lo arregla `install --enable-read-hook`). Con la opción apagada es `[ OK ]`: actúan los hooks, como en la 0.40 |
| Andamiaje | skill local-delegation | la skill **en cada cliente al que se le escribe**: `~/.claude/skills/local-delegation/SKILL.md` y `~/.config/opencode/skill/local-delegation/`. Mirar solo la de Claude Code daba un `[ OK ]` con la de opencode borrada |
| Andamiaje | memoria global | el bloque entre marcadores en `CLAUDE.md` y `AGENTS.md`, y que sea **el del paquete** (sin contar saltos de línea ni espacios al final). Con otro texto da `warn` («desfasado») y `update` lo repone dejando el `.bak`; también si lo editaste a mano dentro de los marcadores |
| Andamiaje | MCP en Claude Code | la entrada `local-delegate` en `~/.claude.json`. `warn` (#705) si está deshabilitada para el proyecto del directorio actual (`projects.<ruta>.disabledMcpServers` o `disabledMcpjsonServers`, lo que deja `/mcp` → deshabilitar; vale el proyecto del directorio o el del ancestro más cercano que tenga entrada), con el remedio `/mcp` → `local-delegate` → habilitar. `update` no lo toca: habilitarlo es decisión tuya |
| Andamiaje | MCP en Codex | la sección `[mcp_servers.local-delegate]` de `~/.codex/config.toml`, **también con sangría**: otros programas reescriben ese fichero a su manera (el plugin de JetBrains lo indenta entero y se come los comentarios). Con el marcador de apertura es nuestra y `[ OK ]`, aunque falte el de cierre; sin marcadores, `warn` y no se pisa |
| Andamiaje | plugin de local-delegate en Codex | si el plugin de **Claude Code** se importó a mano en Codex (`codex plugin marketplace add` + `codex plugin add`): lee la caché `~/.codex/plugins/cache/<marketplace>/local-delegate/<versión>/hooks/hooks.json` y `[plugins."local-delegate@<marketplace>"]` de `~/.codex/config.toml`, sin lanzar `codex`. Codex 0.169.0 solo admite `description` y `hooks` arriba del todo: el `modules` del mod de Claude Code hace que **rechace el fichero entero** con un simple aviso al arrancar, aunque el proceso termine bien. Habilitado así, `warn` con `codex plugin remove local-delegate@<marketplace>` (quita el plugin y su caché y deja intacta la entrada MCP). Sin `modules` también es `warn`: Codex lo carga pero tira los `args` y no expande `${user_config.ld_bin}`. Deshabilitado (o solo en la caché, sin tabla en `config.toml`) o sin plugin, `[ OK ]`; sin `~/.codex`, `[ -- ]`. Una tabla sin `enabled` cuenta como habilitada, como en Codex. Con el formato de Codex, `[ OK ]`, pero eso no prueba que cargue ni que sus hooks estén aprobados: se mira en Codex con `/hooks`. `install` nunca pone este plugin en Codex: a Codex le da la entrada MCP y `AGENTS.md` (issue #668) |
| Andamiaje | hooks de local-delegate en Codex | nuestros cuatro grupos en `~/.codex/hooks.json` (issues #669 y #670), sin lanzar `codex`. Dice por separado tres cosas: **configurados** (están en el fichero), **aprobados** (cuántos tienen `trusted_hash` bajo su clave en `[hooks.state]` de `~/.codex/config.toml`; eso no prueba que la aprobación siga valiendo, lo decide Codex al cargarlos) y **vistos despachar** (la hora del último despacho de cada uno, de `codex-hooks-seen.json` en el directorio de datos). Sin hooks nuestros, `[ OK ]` (son opcionales); si alguno falta, no es el de esta versión o su intérprete ya no existe, `warn` con `local-delegate update`, y tras reparar hay que aprobarlo otra vez en `/hooks`. Si Codex rechazaría el fichero entero (una clave que no conoce, o una marca BOM al principio), `warn`. Avisa también si `config.toml` tiene grupos de hooks en `[hooks]` (Codex dice al arrancar que carga los dos); `[hooks.state]` solo no cuenta. Sin `~/.codex`, `[ -- ]` |
| Andamiaje | CLI de local-delegate en el sandbox de Codex | informativa, solo lee (issue #751): en Windows, la CLI `local-delegate` **no corre desde la herramienta de shell** del sandbox de Codex (`error: uv trampoline failed to canonicalize script path`, medido con `codex sandbox` en la 0.172.0): el sandbox no lee el entorno de `uv tool` en `%APPDATA%/uv` y la shell tampoco recibe el token del daemon, así que ni un lanzador fuera de `uv` serviría. Siempre `[ OK ]`, con la salida: usa las tools MCP `local_*`, que corren fuera del sandbox. Ampliar la lectura del sandbox no se recomienda. Sin `~/.codex`, `[ -- ]` |
| Andamiaje | MCP en opencode | la clave `mcp.local-delegate` de `~/.config/opencode/opencode.json` **o** `opencode.jsonc` — opencode lee los dos y los fusiona |
| Andamiaje | autocompletado del shell | el de `install --shell-completion`, si está: lee el manifiesto `installed.json` y compara cada fichero con el que genera la versión instalada **en el idioma del manifiesto** (así el veredicto no cambia con el idioma de la sesión), y mira que cada perfil listado siga teniendo el bloque que lo carga. No lanza ningún shell. Sin nada instalado, `[ OK ]` «no instalado (opcional)»; fichero de otra versión o distinto, `warn` con `local-delegate update`; fichero ausente, bloque borrado o ficheros sin manifiesto, `warn` con `local-delegate install --shell-completion`; manifiesto, fichero o perfil ilegible, `unknown` |
| Servicios | daemon | `http://127.0.0.1:9393/api/daemon` (versión y pid), y si sirve una versión **distinta de la instalada** |
| Servicios | backend | `BASE_URL/models` |
| Servicios | modelo de cada rol | que el id de modelo de cada rol (`mechanical`, `long`, `code`, `vision`) esté en la lista de `BASE_URL/models`, sea llama-swap o un backend en la nube; un alias cuenta si `/models` lo lista (llama-swap solo los lista con `includeAliasesInList`) y un id de Ollama sin etiqueta cuenta si sale como `<id>:latest`. Los ids de los roles son los del daemon (los manda en `/api/backend`), porque las variables pueden estar solo en su lanzador; con un daemon anterior se usan los de la consola y el detalle lo dice. Si falta el de un rol de texto, `[WARN]` con el id y la variable `LOCAL_DELEGATE_MODEL_*` que lo cambia; si solo falta el de visión, `[OK]` con la nota (solo lo usa `local_describe_image`). Sin respuesta del backend o con un daemon que no manda la lista, `unknown`. Usa el mismo sondeo que `backend` (desde la 0.52.0) |
| Servicios | credencial del backend | si el proceso MCP que arranca **tu cliente** podrá autenticarse. Pregunta al backend **sin** credencial: si lo rechaza y alguna entrada MCP está en modo `stdio`, ese proceso no la tendrá y sus tools `local_*` responderán `401` — aunque el daemon vea el backend perfectamente |
| Servicios | clave del backend en el Llavero | solo en macOS: si la clave del backend está también en el servicio `local-delegate-api-key` del Llavero, que no lee nadie. `[WARN]` si sus valores no coinciden con los del servicio que lee el daemon (`local-delegate-remote@<origen>`, o el viejo `local-delegate-remote` atado a ese host) o si solo está ahí; compara sin enseñar los valores. Las entradas normales del esquema por host (la de otro host, la apartada `local-delegate-remote-unbound`) no avisan |
| Servicios | token del puerto del daemon | la **otra** puerta del mismo camino: si las entradas MCP de los tres clientes pueden entrar al puerto del daemon. Avisa, con el nombre del cliente, de una entrada sin credencial, de un puente cuyo ejecutable ya no existe, de un almacén sin token y de uno que el puerto rechaza |
| Servicios | extensiones | las extensiones instaladas en el entorno, con su versión y si cargaron. Una que no carga es `[FALT]`: hasta que se arregle, el puerto pide credencial y un fichero de política bloquea |
| Servicios | puerta de política en los clientes | solo si hay una extensión que evalúa políticas (`.local-delegate-policy.toml`) o la política es obligatoria en esta máquina: que Claude Code (`~/.claude/settings.json`) y Codex (`codex-tool-guard`, aprobado en `/hooks`) consulten la política antes de leer un fichero, con el intérprete de esta instalación. `[FALT]` si falta en alguno, si ese intérprete ya no existe o si la instalación no tiene uno estable (`uvx`, editable, `.venv`); la pone `install` o `update`. También `[FALT]` si un fichero de política de la carpeta actual no se puede leer, y `[WARN]` si hay uno y nadie lo evalúa |
| Servicios | versión de Claude Code | `claude --version` contra la mínima del plugin (2.1.292); por debajo, `[WARN]` e `install` sigue por settings. Es la versión del **CLI**: la pestaña Code de Claude Desktop y la extensión de VS Code no se pueden medir desde aquí, y piden **2.1.286** y **2.1.299** respectivamente (límite documentado; lo de VS Code no se verificó en vivo). Dentro de WSL no aplica |
| Servicios | plugin de Claude Code | solo con el plugin: `claude plugin list --json` lo lista **instalado** (`[FALT]` si no), **habilitado**, con la **versión del paquete** y con la opción `language` en el idioma vigente (`[WARN]` si no). Dentro de WSL no se espera |
| Servicios | token de Claude Desktop | si la entrada `local-delegate` de Claude Desktop puede entrar al puerto del daemon. Desde la 0.40 la entrada buena es la del **puente** (`local-delegate desktop-bridge`, la escribe `install --desktop` en Windows y macOS): se comprueba que su ejecutable exista y se prueba **el token que lee el puente**. Claude Desktop no pasa tu entorno a sus MCP ni expande `${VAR}`, así que una entrada con `${…}` o con el token escrito tal cual (en la cabecera o en su `env`) da `[WARN]` aunque el daemon la acepte, y el token nunca se imprime. En Linux, donde no hay puente, el token escrito da `[OK]` si el fichero es tuyo y solo tú puedes leerlo (`0600`) y no queda ningún `${…}` sin expandir (desde la 0.47.1, issue #511). Una `${VAR}` cuya `VAR` tiene valor en el `env` de la misma entrada no cuenta como sin expandir, porque la sustituye el propio `mcp-remote` (la forma `--header Authorization:${AUTH_HEADER}` con `env.AUTH_HEADER`, desde la 0.47.2); una que no lo tiene sigue avisando. Para la entrada antigua de `mcp-remote`: Lee `claude_desktop_config.json` (en Windows, `%APPDATA%\Claude\`), saca la cabecera `Authorization` del `--header` de `mcp-remote` y **prueba ese token** contra el puerto, porque va escrito literal y un token viejo tiene la misma forma que uno bueno. Nunca lo imprime. Sin fichero, sin entrada nuestra, por stdio o apuntando a otra máquina, `unknown`. Existe porque al rotar el token `install` arregla los otros tres clientes y este se quedaba en `401` en silencio |
| Backend | llama-swap | versión instalada vs probada |
| Backend | llama-server | versión instalada vs probada |
| Backend | residencia de llama-swap | la config que usa llama-swap (`--config`, si no `LLAMASWAP_CONFIG` de este shell, si no la que dice el daemon): `[ OK ]` con «sin residente» (lo recomendado); con un residente elegido con `--pin`, también `[ OK ]`, e informa de la VRAM que retiene; `warn` si hay un grupo `persistent` con TTL mayor que 0, porque `persistent` no lo mantiene cargado. Mira también las celdas de la [afinidad](Tools.md#afinidad-usar-el-modelo-que-ya-está-cargado): `warn` («afinidad sin base») si la config apunta a otro GGUF bajo el mismo id en esta máquina, si el modelo del rol cambió por variable o si difiere otra parte de la huella (`-ncmoe`, contexto, tamaño, prompt), siempre que alguna tarea use ese modelo; en **otra máquina**, donde los GGUF medidos no existen, lo dice en el detalle («afinidad inerte aquí») sin `[WARN]` |
| Backend | turno del daemon | si el daemon reparte el backend por turno entre los modelos que chocan y, si no, por qué (sin `LLAMASWAP_CONFIG`, `matrix`, backend remoto…). Lo pregunta al daemon; si no contesta, lee la config de este shell y lo dice. Encima, el **turno remoto** (PC+Mac): con el backend en otra máquina, si el daemon de aquella acepta la credencial de esta (`ok`; `warn` si hay un daemon nuestro mal configurado, o con una `LOCAL_DELEGATE_TURN_URL` explícita que no responde; con `auto`, un backend privado que no responde como daemon queda en nota con la pista `LOCAL_DELEGATE_TURN_URL=off`; nada con `off` ni hacia un host público; `warn` con `http://` hacia un host que no es privado). En la máquina del backend (con el daemon contestando), una nota si su daemon no tiene secreto para `/api/turn/` (lo normal con una sola máquina: no cambia el veredicto) y, si lo tiene, `warn` con los modelos cuyo nombre lleva `:`, `/` u otro carácter que el endpoint quita (irían sin turno). La prueba es un `release` de un arrendamiento que no existe. Ver [Remote backend](Remote-backend.md#turno-común-pcmac) |

Cuatro estados, y la diferencia entre los dos últimos importa:

| Estado | Significa | Cuenta para el exit code |
|---|---|---|
| `[ OK ]` | está y como debe estar | no |
| `[WARN]` | está, pero no como debería (versión vieja, entrada puesta a mano, hooks de una instalación anterior) | sí |
| `[FALT]` | falta de verdad, y la línea de abajo dice qué comando lo arregla | sí |
| `[ -- ]` | **no se pudo comprobar**: el cliente no está instalado, faltan permisos, no hay red, o el backend responde `401` (está arriba y falta la credencial en este entorno) | no |

`[ -- ]` nunca es `[FALT]` a propósito: si un archivo ilegible o un cliente ausente se reportaran
como «falta», un arreglo automático posterior sobrescribiría configuración que no es nuestra. El
exit code es **0** sin avisos y **1** con al menos uno.

De las cuarenta y cinco comprobaciones, **«versión publicada» es la única que consulta PyPI**, con un timeout
de dos segundos y degradando a `[ -- ]` si no hay red. Y lo hace **solo en `doctor`**: ni el
reporte de `install` ni el diagnóstico interno de `update` salen a internet por ella —el primero
porque instalar unos hooks no es motivo para hacerlo, y el segundo porque ya pregunta la versión
por su cuenta y sería consultar dos veces lo mismo—.
