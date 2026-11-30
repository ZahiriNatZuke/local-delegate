# Superficies del mod en Claude Desktop (T63, REQ-080)

Fuente y versión: tipos de la API de mods que escribe la CLI 2.1.332 (`plugin-authoring/types/claude-code.d.ts`,
generado al cargar la skill `plugin-authoring`; líneas citadas entre paréntesis) y el código del mod
(`mod/status.js:33-46, 554-612`, comprobaciones en vivo de Desktop del 2026-10-23). **No se probó una sesión real de
Desktop en esta tarea**: eso es T78 (capturas); lo que sigue es documentación de la versión instalada.

## Tabla de elementos (`$.ui.resolve(e)`, tipos 5150-5205)

| Superficie `desktop` | Elementos |
| --- | --- |
| Desktop | Box, Text, Button, Input, Select, Svg, Link, Code, Markdown, Progress, Client, Shader |

`Button` es un botón nativo (1554, 1605-1628); `Link` es un ancla, pero en una superficie remota solo con `https:`; lo
demás se dibuja como texto plano (7766-7781); `Progress` existe en Desktop (11410).

## Dónde se puede dibujar (componentes de `ui.render`)

| Componente | En Desktop | Notas |
| --- | --- | --- |
| `AbovePrompt` (la banda) | sí, ya en uso | Una línea; sin enlace ni props de tipografía (`status.js:43-46`) |
| `Pane` (`$.ui.open`) | sí: «Raised on every attached surface» (14514) | Colocación `dock`, `inline` o `widget` (la forma pequeña, 9909-9913; 14545); en `widget` puede que no lleguen clics |
| `BesidePrompt` | sí, en la pestaña Code, en el hueco junto a la caja de mensaje (14301) | Estrecho; sin `size` en Text |
| `ContextMenu` | sí (clic derecho; filas con Button/Link https) | No sirve para un dashboard |
| `ToolUse`, `AgentRow` | `AgentRow` en Desktop es una línea sin pulsaciones (14392-14397) | No sirve |
| `session.attach` | evento cuando Desktop se conecta (15120-15140) | Permite abrir el panel solo en Desktop |

## Conclusión

Hay una superficie más rica que la banda: **`Pane`** con árbol completo (Box, Text, Progress, Button, Link) y
colocación `widget`. REQ-081 se construye: un panel `Pane` que se abre solo cuando se conecta una superficie
`desktop` (`session.attach`); en la terminal no se abre nada y no cambia nada.

## Límites y comprobaciones pendientes para T78

- El panel del daemon pide token: un enlace a `http://127.0.0.1:9393` se dibuja plano en una superficie remota
  (solo `https:`) y, abierto, daría 401 (`status.js:560-562`). El panel lleva el enlace como `Link`; si Desktop lo
  pinta plano, se queda como texto con la dirección. Verificar en T78.
- En `widget` los clics pueden no llegar: el botón de encendido es útil en `dock`/`inline`; en `widget` solo se ve el
  estado.
- Que `session.attach` llegue con `surface: 'desktop'` y que `$.ui.open` se acepte sin que la persona lo pida, a
  comprobar en una sesión real.
- Modo claro y oscuro: el árbol solo usa colores semánticos (`success`, `warning`, `error`) y `dimColor`, nunca
  colores fijos, para que Desktop los resuelva con su tema.
