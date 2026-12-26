# Revisión final de diseño del panel (2026-12-25)

Agente `impeccable-finish-reviewer`, contexto limpio, sobre las 66 capturas de
`D:\Projects\local-delegate\.playwright-mcp\panel-redesign\` y las notas de dirección. Veredicto: **arreglar**.
Los contrastes con cifra están calculados con los tokens de `theme.css`, no medidos en píxeles.

Coincide con la dirección: orden de secciones y primera vista (1440 y 390), tipografía, material plano con
líneas finas, tema claro. **No diluir:** el campo verde de «Ahora» con las hojas por trozo, el neto como
única cifra grande de «Ahorro» y el papel reglado sin tarjetas.

## Arreglos materiales (en orden)

1. **En oscuro, la banda no distingue «de pago» de «sin conexión».** `paid-1440-dark`, `down-1440-dark`,
   `down-390-dark`: los dos campos son azul noche y se confunden entre sí y con la página (cielo contra
   pizarra 1,07:1; cielo contra papel 1,24:1; pizarra contra papel 1,16:1; el verde llega a 1,82:1).
   Arreglo, bloque oscuro de `theme.css`: `--sky` hacia `oklch(0.40 0.085 235)` y `--slab` a un gris casi
   neutro y más claro, hacia `oklch(0.34 0.012 250)`; volver a medir AA de `--ink-soft` y `--bad` encima.
   Si la web comparte esos tokens y no debe cambiar, crear `--field-sky` y `--field-slab` solo para el
   panel y usarlos en `.field[data-field]`.
2. **El indicador de arriba contradice a la banda cuando el backend falla.** `down-*` dice «EN REPOSO»
   junto a «Caído · nadie escucha»; `real-1440-light` y `real-1024-dark` dicen «EN VIVO» en verde junto a
   «Sin acceso». `paintLive()` en `sections/now.ts` solo mira la actividad: debe mirar antes el backend
   (con tono `bad` o `warn`, texto «Backend caído» o «Sin acceso» y un `data-tone` propio). Además `.state`
   no tiene regla para `data-tone="warn"`: añadir `.state[data-tone="warn"] { color: var(--warn); }`.
3. **Sin conexión, lo viejo sigue pareciendo actual.** `unreachable-1440-light`: el modelo conserva el
   cuadro amarillo y «Procesando» en negrita, «En curso (2)» sigue igual y las cifras de «Ahorro» van a
   plena tinta bajo la línea de error. Arreglo: en `[data-stale="true"]`, quitar el relleno a `.mark-state`
   y bajar el peso de `.model-state` y `.call-tool`; poner junto al título «último dato: hh:mm»; atenuar
   `#saving` y `#detail` cuando `daemonLost()` sea cierto, con un color suave que conserve AA, no opacidad.
4. **No se puede saber por qué falló una delegación.** La fila que falla solo lleva una ✕ roja;
   `sections/detail.ts` (líneas 18 y 34) deja la causa en un `title`, que con el dedo no existe, y el
   diálogo (`eventRows()` en `lib/activity.ts`) no trae resultado, causa, hora, latencia con espera e
   inferencia ni caracteres. Arreglo: en `eventRows()`, abrir con «Resultado» (correcta, o falló con su
   clase de error en `--bad`), luego hora, latencia con su reparto y caracteres de entrada y salida; en la
   tabla, la causa corta como chip `bad`; renombrar «Estado: rechazados» a «Parámetros rechazados».
5. **A 390 px no hay cómo moverse por la página.** `.top nav { display: none }` quita las secciones y
   `.filters { position: static }` hace que el rango se pierda al bajar (la página mide entre 6000 y
   8000 px). Arreglo, en `max-width: 760px`: `nav` como fila propia de cuatro enlaces de 44 px, a lo ancho
   y `sticky`, sin sacar de la primera vista la primera delegación en curso (por ejemplo, `.live` a la
   línea de la marca y la versión oculta ahí).
6. **La memoria sale en rojo en uso normal, y solo lo dice el color.** VRAM al 91 % en rojo y RAM al 73 %
   en ámbar (`sections/machine.ts:11`: aviso al 70 %, alarma al 88 %). Con un modelo montado, llenar la
   VRAM es lo esperado. Arreglo: VRAM sin tono de alarma o solo desde el 97 %; RAM, aviso desde 85 % y
   alarma desde 93 %; cuando salte, la palabra junto al porcentaje («justa», «al límite»).
7. **En móvil, las tablas esconden las columnas que importan.** «Equivalente a precio de API» se corta en
   «Casos»; «Quién delegó» pierde tokens netos y reparto; «Por proyecto» corta el reparto y «Procesos» la
   VRAM; nada indica que se puede deslizar. Arreglo a 760 px o menos, con el tratamiento de `.activity`:
   coste con modelo y estimación en la primera línea y el resto en la segunda; clientes con nombre, netos y
   reparto, y debajo el desglose; proyectos y procesos con menos relleno y cabeceras cortas; donde quede
   deslizamiento, primera columna fija y un borde de corte visible.
8. **El desglose de coste se come la sección con datos reales** (16 filas, unos 640 px, columna izquierda
   vacía). Arreglo en `sections/saving.ts`: las 5 filas de mayor estimación más «Otras (n)» con su suma, y
   la tabla completa en el diálogo de coste. Ninguna fila se pierde.
9. **Con API de pago, los rótulos dicen algo falso**: «Generado: salida de los modelos locales» y «Coste
   local: entrada leída por la GPU». Arreglo: que las notas dependan de `backendKind()`; para pago,
   «Generado: salida del modelo» y «Entrada procesada: leída por el backend»; si el rango mezcla los dos
   orígenes, el texto neutro.
10. **El gasto real queda por debajo del equivalente teórico**, con el mismo peso y formato. Arreglo en
    `Saving.astro`: con backend de pago, «Gasto del backend» antes que «Equivalente», y el equivalente a
    tamaño de tabla (1,125 rem).
11. **Las tablas anchas obligan a adivinar la fila.** «Por proyecto» separa el nombre de su primera cifra
    unos 800 px; en «Actividad» hay un hueco entre caracteres y latencia mientras «Input» y «Cómputo»
    repiten `path` y `Local`. Arreglo: limitar «Por proyecto» a unos 820 px o llenar el hueco con una barra
    de reparto en `--local`; anchos fijos en «Actividad» con `colgroup` y el sobrante a «Modelo»; atenuar
    `path` y `Local` y dejar a plena tinta lo distinto; resaltado al pasar el ratón en todas las tablas.
12. **Los diálogos abren con el título tapado y hablan de una interfaz que ya no existe.**
    `openInfo()` usa `scrollIntoView({ block: "start" })` sin margen: `.dialog-body > section
    { scroll-margin-top: 64px; }`. En `es/panel.json` (líneas 135, 172, 357, 358 y 465) y sus pares en
    inglés: «Qué mide esta tarjeta» → «Qué mide»; «la tarjeta de al lado» → «el equivalente a precio de API».
13. **El diálogo de coste es un muro de texto con las cifras enterradas** y repite el título tres veces.
    Arreglo: frase principal, una línea de aviso («no es dinero ahorrado») y el resto con `.facts`:
    Cobertura, Modelo supuesto, Relecturas, Densidad, Fuera de la cifra, Fecha de precios.
14. **Los estados vacíos ocupan casi lo mismo y no dicen qué pasa.** La misma frase sale dos veces; el
    primer uso muestra «Sin actividad en el rango seleccionado»; si falla `/api/stats`, la zona de gráficas
    desaparece sin nada en su sitio. Arreglo: sin delegaciones, quitar el aviso de `.charts` y dejar el de
    «Actividad»; con el registro vacío, «Sin delegaciones todavía» también en Ahorro y Detalle; con rango
    vacío, un botón «Ver todo el histórico»; la mitad de márgenes en `#detail` y `#machine` sin datos; con
    `/api/stats` caído, el aviso de error en el sitio de las gráficas.
15. **La banda repite estados, y los modelos fríos tapan al que trabaja.** Cada modelo lleva dos palabras
    para lo mismo («Frío / Sin cargar»); a 390 son dos líneas por modelo. Arreglo en `paintBackend()`:
    `model-status` solo si contradice al estado (si no, en el `title` o el diálogo); subir los activos y en
    espera; a 390, los fríos en líneas de una sola altura.

## Pulido

- «Tokens valorados» repite el neto cuando coinciden: enseñarlo solo si difiere.
- «Latencia» no dice que es un promedio: ponerlo en su nota.
- Mezcla de idiomas: «Chars in→out», «Input», «T (tokens)», «Bytes leídos server-side» → «Caracteres»,
  «Entrada», «Tokens».
- 17.232.705 B se lee mejor como 16,4 MiB, con el número exacto en el `title`.
- «Errores» siempre en rojo: dejar el rojo a partir de un umbral.
- El punto marrón de «Pruebas» (ventana abierta) no tiene texto visible: «Pruebas · abierta».
- El texto de los diálogos anchos se corta a unos 580 px: bajar `dialog.wide` a 640 px o soltar el
  `max-width` de los párrafos.
- `.source-figure .unit` hereda el `letter-spacing`: ponerlo a 0.
- En `no-js`, el aviso sale encima de la marca: invertir el orden.
- En `no-chartjs`, la tabla de días se corta a media fila: `max-height` a filas enteras.
- `paid-390-light-first` muestra el texto crudo `panel.section.saving`: recapturar para confirmar si era de
  un servidor con textos viejos.
- En `remote-1440`, la última delegación dice «Local» y la tabla «Remoto»: comprobar si es el dato
  simulado o un fallo real.
- Techo sin alcanzar: la hoja contable solo aparece en «En curso»; el detalle de una delegación troceada
  enseña los trozos como número.

## Capturas a rehacer

`real-1440-dark-first`, `real-detail-1440-dark`, `dialog-hooks-*` y `normal-1440-light-en` son de una
construcción anterior; `real-1440-dark-first` y `no-chartjs-1440-light` no muestran el inicio de la página.
