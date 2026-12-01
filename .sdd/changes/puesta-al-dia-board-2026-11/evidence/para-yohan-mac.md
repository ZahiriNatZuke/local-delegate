# Lista de la Mac «Para Yohan»

Esto es lo que solo puedes hacer tú en la Mac. Viene de la tarjeta «Arreglos locales de la Mac tras la auditoría del 2026-11-09» (diez acciones) y de las pruebas reales de REQ-070 a REQ-073. Va en orden: primero actualizar, luego `doctor`, luego arreglos y pruebas.

Nota: no hace falta copiar ningún token ni clave. Ningún comando de esta lista imprime valores secretos. Si alguna salida te muestra una clave, para y no la compartas.

## Paso 0: actualizar a la 0.57.0

1. Mira primero qué cambiaría, sin tocar nada:
   ```
   local-delegate install --dry-run
   ```
   Debe terminar con una línea de simulación y no debe cambiar nada en tu Mac. Si te pide una clave o un provider que no reconoces, para y dímelo.
2. Instala la versión:
   ```
   local-delegate install
   ```
3. Comprueba la versión:
   ```
   local-delegate --version
   ```
   Debe decir `0.57.0`. Si dice otra cosa, la actualización no llegó: repite el paso 2 y, si sigue igual, avísame con la salida.

## Paso 1: primer `doctor`

```
local-delegate doctor
```

Léelo en pantalla. No hace falta mandarlo a nadie. Los avisos de los pasos siguientes salen aquí. Si el `doctor` falla con un error de Python, copia la primera línea del error y avísame.

## Arreglos locales (los diez de la tarjeta)

### 1. Recalcular el coste

- Acción: `local-delegate recompute-cost`
- Si va bien: termina sin error y solo escribe en la carpeta de logs.
- Si no: copia la primera línea del error y avísame.

### 2. Un solo servicio del Llavero para la clave del backend

- Acción: en el `doctor` del paso 1, mira el aviso de la credencial del backend (REQ-073). Dice en qué servicios del Llavero está la clave y cuál lee el daemon.
- Comprobar que existe un servicio sin ver su valor:
  ```
  security find-generic-password -s NOMBRE_DEL_SERVICIO >/dev/null 2>&1 && echo existe
  ```
- Borrar el que el daemon no lee (el nombre exacto es el que dijo el `doctor`):
  ```
  security delete-generic-password -s NOMBRE_DEL_SERVICIO_SOBRANTE
  ```
- Si va bien: el `doctor` ya no avisa de dos claves.
- Si no: no borres nada a ciegas. Si dudas cuál es el correcto, dime qué dice el aviso (sin valores) y lo decidimos.

### 3. `LOCAL_DELEGATE_BASE_URL` en un solo sitio

- Acción: busca en qué ficheros aparece, sin mostrar valores (solo nombres de fichero):
  ```
  grep -l LOCAL_DELEGATE_BASE_URL ~/.zshrc ~/.zprofile ~/.claude/settings.json 2>/dev/null
  ```
  Deja la variable en un solo fichero y quítala de los demás editando a mano.
- Si va bien: el grep anterior solo devuelve un fichero.
- Si no: copia los nombres de fichero que salgan y avísame.

### 4. Quitar `LD_HOOK_TELEMETRY_LOG` y archivar el log de 18 MB

- Busca el lanzador que la define:
  ```
  grep -l LD_HOOK_TELEMETRY_LOG ~/.zshrc ~/.zprofile ~/.claude/settings.json 2>/dev/null
  ```
  Quita esa línea del fichero que salga, a mano.
- Mira el tamaño del log que apuntaba esa variable (la ruta la sabes por la línea que quitaste; si no, pregúntame):
  ```
  ls -lh RUTA_DEL_LOG
  ```
- Muévelo a una carpeta aparte, no lo borres:
  ```
  mkdir -p ~/local-delegate-archivo && mv RUTA_DEL_LOG ~/local-delegate-archivo/
  ```
- Si va bien: el fichero está en `~/local-delegate-archivo/` y el grep del primer comando ya no encuentra la variable.

### 5. Decidir `LD_HOOK_READ_BLOCK`

- Esto es una decisión tuya, no un comando. Busca dónde se define:
  ```
  grep -l LD_HOOK_READ_BLOCK ~/.zshrc ~/.zprofile ~/.claude/settings.json 2>/dev/null
  ```
- Opciones: dejarla sin definir (el valor por defecto es `0`, sin bloqueo) o ponerla en `1` (bloquea la lectura). Si no tienes clara la diferencia, déjala como está y dímelo.
- Si va bien: queda definida como decidiste, en un solo sitio.

### 6. Versión de `mcp-remote`

- Mira la versión instalada:
  ```
  mcp-remote --version
  ```
- Fija la versión exacta que indica la tarjeta (no la copié aquí; si no la tienes a mano, dime y la saco).
- Si va bien: `mcp-remote --version` muestra esa versión.
- Si no: no cambies la versión sin esa indicación exacta.

### 7. `stderr` fuera de `/tmp`

- Reinstala el servicio que escribe los logs del LaunchAgent:
  ```
  local-delegate service install
  ```
- Mira la carpeta de logs nueva:
  ```
  ls ~/Library/Logs/local-delegate/
  ```
- Borra a mano los logs viejos que queden en `/tmp` (busca con `ls /tmp | grep -i local-delegate`).
- Si va bien: hay ficheros nuevos en `~/Library/Logs/local-delegate/` y no quedan logs de local-delegate en `/tmp`.
- Si no: copia la primera línea del error y avísame.

### 8. Borrar restos de nombres antiguos

- Acción: el `doctor` del paso 1 avisa de restos (REQ-072). Muévelos con:
  ```
  local-delegate doctor --archive-legacy
  ```
  Esto no borra nada: los mueve a una carpeta con fecha.
- Si va bien: el `doctor` ya no avisa de restos.
- Si no: no borres a mano. Avísame con la salida.

### 9. Permiso `read:project` de `gh`

- Acción:
  ```
  gh auth refresh -s read:project
  ```
  Se abre el navegador. Acepta el permiso allí.
- Comprobar:
  ```
  gh auth status
  ```
  Debe aparecer `read:project` entre los permisos.
- Si va bien: aparece `read:project`.
- Si no: avísame con la salida, sin pegar tokens.

### 10. Quitar `local_*` de agentes ajenos

- Busca qué agentes lo tienen:
  ```
  grep -l "local_" ~/.claude/agents/*.md 2>/dev/null
  ```
- Quita de su lista de tools las entradas `mcp__local-delegate__local_*`, solo en los agentes que la tarjeta marca como ajenos.
- Si va bien: los agentes que no son de este proyecto ya no listan `local_*`.
- Si no: dime qué agentes salieron y lo vemos.

## Pruebas reales de REQ-070 a REQ-073

### Prueba A: clientes de prueba aparte y versiones viejas juntas (REQ-070)

- Acción: `local-delegate doctor`
- Qué debe ver si va bien: una línea aparte con los clientes de prueba (`probe`, `t`, `mcp-remote-fallback-test`), y `mcp-remote` aparece una sola vez con el número de versiones. Nada en rojo ni en `warn`.
- Si no: copia la sección de clientes del `doctor` y avísame.

### Prueba B: sello de instalación (REQ-071)

- Acción: antes del paso 0 el `doctor` podía avisar del sello. Ahora, tras `local-delegate install`, corre otra vez:
  ```
  local-delegate doctor
  ```
- Qué debe ver si va bien: ningún aviso sobre `install-state` o el sello de la instalación.
- Si no: ejecuta `local-delegate update` y repite el `doctor`. Si sigue, avísame.

### Prueba C: restos archivados (REQ-072)

- Acción: después del paso 8, `local-delegate doctor`.
- Qué debe ver si va bien: ningún aviso de restos con nombres antiguos. Los ficheros están en una carpeta con fecha en `~/`, no borrados.
- Si no: avísame con la salida.

### Prueba D: Llavero y log del LaunchAgent (REQ-073)

- Acción 1: `local-delegate doctor`. Debe avisar de una sola clave del backend y no mostrar valores.
- Acción 2: haz una llamada cualquiera al backend desde Claude (por ejemplo, pedir un resumen corto con una herramienta local). Luego mira el **log de uso**, que es donde van las llamadas:
  ```
  ls -lt ~/Library/Application\ Support/local-delegate/ | head -5
  ```
- Acción 3: comprueba que el LaunchAgent escribe fuera de `/tmp`:
  ```
  ls -l ~/Library/Logs/local-delegate/
  ```
- Qué debe ver si va bien: el `doctor` no avisa de dos claves; el fichero `usage-AAAAMM.jsonl` de `~/Library/Application Support/local-delegate/` tiene una línea nueva de esa llamada; la carpeta `~/Library/Logs/local-delegate/` existe con `local-delegate.log` y `local-delegate.err` y no aparece nada nuevo en `/tmp`. Con el LaunchAgent en `--log-level warning`, esos dos ficheros de `~/Library/Logs` pueden quedar casi vacíos: guardan la salida del proceso, no las llamadas.
- Si no: copia la última línea del log de uso (sin datos personales) y avísame.

## Cuando termines

Dime en una línea qué pasos hiciste y cuáles fallaron, y pega solo las primeras líneas de error si las hubo. Con eso cerramos la tarea de la Mac.
