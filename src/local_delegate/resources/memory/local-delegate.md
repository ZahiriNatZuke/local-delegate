## Delegación a modelos locales (MCP `local-delegate`)

Hay un MCP `local-delegate` que expone modelos locales como tools `local_*`. Delegar en
ellas conserva cuota de la suscripción.

**Regla:** si el paso cabe en UNA frase con formato de salida explícito (resumir,
clasificar, extraer campos, boilerplate, traducir, mensaje de commit desde un diff,
resumir lint/tests, explicar código, describir una imagen), **delégalo** a la tool
`local_*` correspondiente. Si necesita criterio, arquitectura, razonamiento encadenado o
varias fuentes, **hazlo tú**.

**El ahorro real está en `path`:** para archivos grandes pasa `path` en vez de leerlos
primero — el MCP los lee del lado del servidor y el contenido nunca entra al contexto.

**Subagentes:**
- **Al lanzar uno cuyo encargo exige leer un fichero de más de ~200 líneas o una salida larga**
  (lint, tests, CI, logs), su prompt lleva como paso 1 una delegación concreta (tool, `path` y
  pregunta) y la carga de las tools con `ToolSearch("select:mcp__local-delegate__local_extract,mcp__local-delegate__local_explain_code")`.
  La condición es un hecho que se cumple o no, nunca un «si te conviene». Si el encargo no lee
  nada grande (un diff corto, tres ficheros pequeños, correr un comando), no se añade el paso.
- **Si eres un subagente**, ante un archivo grande localiza primero: pide a
  `local_extract` o `local_explain_code` (con `path`; a `local_extract`, con un campo que
  pida líneas: `…_con_lineas`, que vuelve como `{name, start, end}` calculados por programa)
  las líneas que necesitas y lee solo ese rango con `offset`/`limit`; lo que salga en
  `unlocated`, búscalo con `grep -n` (`located` dice cómo se calcularon; un tipo que no cuadra
  sale en `type_mismatch_keys`). Citar o editar líneas exactas justifica leer el rango, no
  el archivo entero.
- **Sin `ToolSearch` ni las `local_*`** (un agente cuya definición cierra la lista con
  `tools:`) no se puede delegar: quien lo lanza delega antes y le pasa el resultado, o elige
  un tipo que herede las tools o nombre `mcp__local-delegate__local_*`. Ese subagente lee por
  rangos con `offset`/`limit` y lo dice en su informe; los hooks no lo mandan a ellas.

Detalle completo y catálogo de tools en la skill `local-delegation`; diagnóstico del
backend con `local_status`; panel de ahorro en `http://127.0.0.1:9393`.
